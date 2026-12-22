"""Versioned catalog and agent grants; only fixed local built-ins can be tested."""

import json
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from jsonschema import Draft202012Validator, ValidationError
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DBSession

from .agents import StrictModel, fingerprint, timestamp
from .database import get_db
from .model_connections import WorkspaceId
from .models import Agent, Membership, Tool, ToolGrant, ToolTest, ToolVersion, User, Workspace, now
from .tool_contracts import ToolFields
from .local_tools import execute_builtin


class CreateTool(ToolFields):
    request_id: UUID


class UpdateTool(ToolFields):
    expected_version: int = Field(ge=1, strict=True)


class SetGrant(StrictModel):
    reviewed_version: int = Field(ge=1, strict=True)
    expected_revision: int | None = Field(default=None, ge=1, strict=True)
    enabled: bool = Field(default=True, strict=True)
    max_argument_bytes: int = Field(default=8192, ge=128, le=16384, strict=True)


class TestBuiltin(StrictModel):
    agent_id: UUID
    request_id: UUID
    arguments: dict = Field(default_factory=dict)


def snapshot(tool):
    return {
        key: getattr(tool, key)
        for key in [
            "name",
            "description",
            "owner_id",
            "kind",
            "risk",
            "effect",
            "enabled",
            "input_schema",
            "output_schema",
            "configuration",
        ]
    }


def tool_router(authenticated, audit):
    router = APIRouter()

    def authorize(db, request, user, wid, write=False, test=False):
        workspace = db.scalar(
            select(Workspace).where(Workspace.id == wid).with_for_update()
            if write or test
            else select(Workspace).where(Workspace.id == wid)
        )
        member = db.scalar(
            select(Membership)
            .where(Membership.workspace_id == wid, Membership.user_id == user.id)
            .execution_options(populate_existing=True)
        )
        if (
            not workspace
            or not user.onboarded
            or not member
            or member.status != "active"
            or (write and member.role != "Workspace admin")
            or (test and member.role not in {"Workspace admin", "Agent developer"})
        ):
            audit(db, request, "tool.access", "denied", user.id, "tool_catalog", workspace_id=wid)
            db.commit()
            raise HTTPException(403, "Tool access denied")
        return member

    def find(db, wid, tid):
        tool = db.scalar(
            select(Tool)
            .where(Tool.id == str(tid), Tool.workspace_id == wid)
            .execution_options(populate_existing=True)
        )
        if not tool:
            raise HTTPException(404, "Tool not found")
        return tool

    def approval(tool):
        return tool.effect == "write" or tool.risk == "high"

    def dto(db, tool, role):
        owner = db.get(User, tool.owner_id)
        return {
            "id": tool.id,
            "workspaceId": tool.workspace_id,
            **snapshot(tool),
            "ownerName": owner.name if owner else "Former user",
            "version": tool.version,
            "createdAt": timestamp(tool.created_at),
            "updatedAt": timestamp(tool.updated_at),
            "canManage": role == "Workspace admin",
            "canTest": role in {"Workspace admin", "Agent developer"}
            and tool.kind == "builtin"
            and tool.enabled
            and not approval(tool),
            "canRequestApproval": role in {"Workspace admin", "Agent developer"}
            and tool.kind == "builtin"
            and tool.enabled,
            "approvalRequired": approval(tool),
            "health": "local_builtin" if tool.kind == "builtin" else "not_verified",
            "playgroundInvocationEnabled": False,
        }

    def state(tool, grant, agent):
        if not grant.enabled:
            return "revoked"
        if not tool.enabled:
            return "tool_disabled"
        if agent.lifecycle == "archived":
            return "agent_archived"
        if grant.tool_version != tool.version:
            return "review_required"
        return "configured"

    def grant_json(tool, grant, agent):
        return {
            "id": grant.id,
            "agentId": agent.id,
            "agentName": agent.name,
            "toolVersion": grant.tool_version,
            "enabled": grant.enabled,
            "maxArgumentBytes": grant.max_argument_bytes,
            "revision": grant.revision,
            "state": state(tool, grant, agent),
        }

    def values(db, wid, user, body, existing=None):
        owner = body.owner_id or (existing.owner_id if existing else user.id)
        target = db.scalar(
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(
                User.id == owner,
                User.active.is_(True),
                User.onboarded.is_(True),
                Membership.workspace_id == wid,
                Membership.status == "active",
            )
        )
        if not target:
            raise HTTPException(422, "Choose an active workspace member as owner")
        collision = db.scalar(
            select(Tool).where(
                Tool.workspace_id == wid,
                Tool.normalized_name == body.name.casefold(),
                Tool.id != (existing.id if existing else ""),
            )
        )
        if collision:
            raise HTTPException(409, "A tool with this name already exists")
        return {
            "name": body.name,
            "normalized_name": body.name.casefold(),
            "description": body.description,
            "owner_id": owner,
            "kind": body.kind,
            "risk": body.risk,
            "effect": body.effect,
            "enabled": body.enabled,
            "configuration": body.configuration,
            "input_schema": body.input_schema,
            "output_schema": body.output_schema,
        }

    @router.get("/api/workspaces/{wid}/tools")
    def catalog(
        wid: WorkspaceId,
        request: Request,
        search: str = Query("", max_length=100),
        kind: str | None = Query(None, pattern="^(builtin|http|database|knowledge|mcp)$"),
        limit: int = Query(25, ge=1, le=100),
        offset: int = Query(0, ge=0, le=1000000),
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        member = authorize(db, request, user, wid)
        filters = [Tool.workspace_id == wid]
        if search.strip():
            filters.append(func.lower(Tool.name).contains(search.strip().lower(), autoescape=True))
        if kind:
            filters.append(Tool.kind == kind)
        rows = db.scalars(
            select(Tool).where(*filters).order_by(Tool.updated_at.desc(), Tool.id).limit(limit).offset(offset)
        )
        result = {
            "tools": [dto(db, t, member.role) for t in rows],
            "total": db.scalar(select(func.count()).select_from(Tool).where(*filters)),
            "canManage": member.role == "Workspace admin",
        }
        db.commit()
        return result

    @router.post("/api/workspaces/{wid}/tools", status_code=201)
    def create(
        wid: WorkspaceId,
        body: CreateTool,
        request: Request,
        response: Response,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        member = authorize(db, request, user, wid, True)
        mark = fingerprint(body.model_dump(mode="json", exclude={"request_id"}))
        old = db.scalar(
            select(Tool).where(Tool.workspace_id == wid, Tool.request_key == str(body.request_id))
        )
        if old:
            if old.created_by != user.id or old.creation_fingerprint != mark:
                raise HTTPException(409, "Creation request already used")
            response.status_code = 200
            result = dto(db, old, member.role)
            db.commit()
            return result
        tool = Tool(
            workspace_id=wid,
            created_by=user.id,
            request_key=str(body.request_id),
            creation_fingerprint=mark,
            **values(db, wid, user, body),
        )
        db.add(tool)
        db.flush()
        db.add(ToolVersion(tool_id=tool.id, number=1, snapshot=snapshot(tool), created_by=user.id))
        audit(
            db,
            request,
            "tool.created",
            "success",
            user.id,
            tool.id,
            {"tool_id": tool.id, "version": 1},
            workspace_id=wid,
        )
        result = dto(db, tool, member.role)
        db.commit()
        return result

    @router.get("/api/workspaces/{wid}/tools/{tid}")
    def detail(
        wid: WorkspaceId,
        tid: UUID,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        member = authorize(db, request, user, wid)
        tool = find(db, wid, tid)
        grants = db.execute(
            select(ToolGrant, Agent)
            .join(Agent, ToolGrant.agent_id == Agent.id)
            .where(ToolGrant.workspace_id == wid, ToolGrant.tool_id == tool.id, Agent.workspace_id == wid)
            .order_by(Agent.name)
            .limit(100)
        )
        result = {"tool": dto(db, tool, member.role), "grants": [grant_json(tool, g, a) for g, a in grants]}
        db.commit()
        return result

    @router.patch("/api/workspaces/{wid}/tools/{tid}")
    def update_tool(
        wid: WorkspaceId,
        tid: UUID,
        body: UpdateTool,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        member = authorize(db, request, user, wid, True)
        tool = find(db, wid, tid)
        if tool.version != body.expected_version:
            raise HTTPException(409, "Tool changed. Reload before editing.")
        if body.kind != tool.kind or (tool.kind == "builtin" and body.configuration != tool.configuration):
            raise HTTPException(422, "Tool kind and built-in operation cannot be changed")
        for k, v in values(db, wid, user, body, tool).items():
            setattr(tool, k, v)
        tool.version += 1
        tool.updated_at = now()
        db.add(ToolVersion(tool_id=tool.id, number=tool.version, snapshot=snapshot(tool), created_by=user.id))
        audit(
            db,
            request,
            "tool.updated",
            "success",
            user.id,
            tool.id,
            {"tool_id": tool.id, "version": tool.version},
            workspace_id=wid,
        )
        result = dto(db, tool, member.role)
        db.commit()
        return result

    @router.get("/api/workspaces/{wid}/tools/{tid}/versions")
    def versions(
        wid: WorkspaceId,
        tid: UUID,
        request: Request,
        before: int | None = Query(None, ge=1),
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        authorize(db, request, user, wid)
        tool = find(db, wid, tid)
        filters = [ToolVersion.tool_id == tool.id]
        if before:
            filters.append(ToolVersion.number < before)
        rows = list(
            db.scalars(select(ToolVersion).where(*filters).order_by(ToolVersion.number.desc()).limit(51))
        )
        result = {
            "versions": [
                {
                    "id": v.id,
                    "number": v.number,
                    "createdAt": timestamp(v.created_at),
                    "createdBy": v.created_by,
                }
                for v in rows[:50]
            ],
            "nextBefore": rows[49].number if len(rows) > 50 else None,
        }
        db.commit()
        return result

    @router.get("/api/workspaces/{wid}/tools/{tid}/versions/{vid}")
    def version_detail(
        wid: WorkspaceId,
        tid: UUID,
        vid: UUID,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        authorize(db, request, user, wid)
        tool = find(db, wid, tid)
        v = db.scalar(select(ToolVersion).where(ToolVersion.tool_id == tool.id, ToolVersion.id == str(vid)))
        if not v:
            raise HTTPException(404, "Tool version not found")
        result = {
            "id": v.id,
            "number": v.number,
            "snapshot": v.snapshot,
            "createdAt": timestamp(v.created_at),
        }
        db.commit()
        return result

    @router.put("/api/workspaces/{wid}/tools/{tid}/grants/{aid}")
    def set_grant(
        wid: WorkspaceId,
        tid: UUID,
        aid: UUID,
        body: SetGrant,
        request: Request,
        response: Response,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        authorize(db, request, user, wid, True)
        tool = find(db, wid, tid)
        agent = db.scalar(
            select(Agent).where(Agent.id == str(aid), Agent.workspace_id == wid, Agent.kind == "native")
        )
        if not agent:
            raise HTTPException(422, "Choose a native agent in this workspace")
        if body.enabled and agent.lifecycle == "archived":
            raise HTTPException(409, "Restore the agent before granting access")
        if body.enabled and body.reviewed_version != tool.version:
            raise HTTPException(409, "Review the current tool version before granting access")
        old = db.scalar(
            select(ToolGrant).where(
                ToolGrant.workspace_id == wid, ToolGrant.tool_id == tool.id, ToolGrant.agent_id == agent.id
            )
        )
        if old and body.expected_revision is None:
            if (
                old.enabled == body.enabled
                and old.tool_version == body.reviewed_version
                and old.max_argument_bytes == body.max_argument_bytes
            ):
                result = grant_json(tool, old, agent)
                db.commit()
                return result
            raise HTTPException(409, "Grant already exists. Reload before changing it.")
        if old and old.revision != body.expected_revision:
            raise HTTPException(409, "Grant changed. Reload before saving.")
        if not old and body.expected_revision is not None:
            raise HTTPException(409, "Grant no longer exists")
        grant = old or ToolGrant(
            workspace_id=wid,
            tool_id=tool.id,
            agent_id=agent.id,
            tool_version=tool.version,
            updated_by=user.id,
        )
        if not old:
            db.add(grant)
            response.status_code = 201
        else:
            grant.revision += 1
        if body.enabled:
            grant.tool_version = tool.version
        grant.enabled = body.enabled
        grant.max_argument_bytes = body.max_argument_bytes
        grant.updated_by = user.id
        grant.updated_at = now()
        db.flush()
        audit(
            db,
            request,
            "tool.grant_changed",
            "success",
            user.id,
            tool.id,
            {
                "tool_id": tool.id,
                "agent_id": agent.id,
                "enabled": grant.enabled,
                "version": grant.tool_version,
            },
            workspace_id=wid,
        )
        result = grant_json(tool, grant, agent)
        db.commit()
        return result

    @router.post("/api/workspaces/{wid}/tools/{tid}/test", status_code=201)
    def test_builtin(
        wid: WorkspaceId,
        tid: UUID,
        body: TestBuiltin,
        request: Request,
        response: Response,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        authorize(db, request, user, wid, test=True)
        tool = find(db, wid, tid)
        agent = db.scalar(
            select(Agent).where(
                Agent.id == str(body.agent_id), Agent.workspace_id == wid, Agent.kind == "native"
            )
        )
        grant = db.scalar(
            select(ToolGrant).where(
                ToolGrant.workspace_id == wid,
                ToolGrant.tool_id == tool.id,
                ToolGrant.agent_id == str(body.agent_id),
            )
        )
        if (
            not agent
            or not grant
            or state(tool, grant, agent) != "configured"
            or approval(tool)
            or tool.kind != "builtin"
        ):
            audit(
                db,
                request,
                "tool.test",
                "denied",
                user.id,
                tool.id,
                {"tool_id": tool.id, "agent_id": str(body.agent_id)},
                workspace_id=wid,
            )
            db.commit()
            raise HTTPException(
                403,
                "Direct tests require an enabled, current-version grant for a low/medium-risk built-in. Sensitive built-ins use Governance approval; external invocation remains pending.",
            )

        def invalid(reason, detail):
            audit(
                db,
                request,
                "tool.test",
                "denied",
                user.id,
                tool.id,
                {"tool_id": tool.id, "agent_id": agent.id, "reason": reason},
                workspace_id=wid,
            )
            db.commit()
            raise HTTPException(422, detail)

        try:
            encoded = json.dumps(body.arguments, allow_nan=False, ensure_ascii=False).encode()
        except (ValueError, TypeError, RecursionError):
            invalid("invalid_json", "Arguments must be finite JSON values")
        if len(encoded) > grant.max_argument_bytes:
            invalid("argument_limit", "Arguments exceed the agent grant limit")
        try:
            Draft202012Validator(tool.input_schema).validate(body.arguments)
        except (ValidationError, RecursionError):
            invalid("schema_mismatch", "Arguments do not match the tool input schema")
        mark = fingerprint(
            {"tool_id": tool.id, "agent_id": agent.id, "version": tool.version, "arguments": body.arguments}
        )
        previous = db.scalar(
            select(ToolTest).where(
                ToolTest.workspace_id == wid,
                ToolTest.user_id == user.id,
                ToolTest.request_key == str(body.request_id),
            )
        )
        if previous:
            if previous.request_fingerprint != mark:
                raise HTTPException(409, "Test request already used")
            response.status_code = 200
            result = {"id": previous.id, "result": previous.result, "toolVersion": previous.tool_version}
            db.commit()
            return result
        result = execute_builtin(tool.configuration["operation"], body.arguments)
        Draft202012Validator(tool.output_schema).validate(result)
        record = ToolTest(
            workspace_id=wid,
            tool_id=tool.id,
            agent_id=agent.id,
            user_id=user.id,
            tool_version=tool.version,
            request_key=str(body.request_id),
            request_fingerprint=mark,
            result=result,
        )
        db.add(record)
        db.flush()
        audit(
            db,
            request,
            "tool.test",
            "success",
            user.id,
            tool.id,
            {"tool_id": tool.id, "agent_id": agent.id, "test_id": record.id, "version": tool.version},
            workspace_id=wid,
        )
        response_data = {"id": record.id, "result": result, "toolVersion": tool.version}
        db.commit()
        return response_data

    return router
