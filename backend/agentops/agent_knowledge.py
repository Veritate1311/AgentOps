"""Explicit Admin capability grants and editor-controlled knowledge bindings."""

from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session as DBSession
from .agents import KnowledgeBinding, NativeConfiguration, StrictModel
from .database import get_db
from .knowledge_access import validate_attachments
from .model_connections import WorkspaceId
from .models import Agent, AgentKnowledgeGrant, KnowledgeGrant, KnowledgeSource, Membership, Workspace, now


class GrantCapability(StrictModel):
    enabled: bool = Field(default=True, strict=True)
    expected_revision: int | None = Field(default=None, ge=1, strict=True)


class SetBindings(StrictModel):
    expected_revision: int = Field(ge=1, strict=True)
    knowledge_sources: list[KnowledgeBinding] = Field(default_factory=list, max_length=3)


def agent_knowledge_router(authenticated, audit):
    router = APIRouter()

    def scope(db, request, user, wid, aid, admin=False, edit=False):
        workspace = db.scalar(select(Workspace).where(Workspace.id == wid).with_for_update())
        member = db.scalar(
            select(Membership).where(Membership.workspace_id == wid, Membership.user_id == user.id)
        )
        if (
            not workspace
            or not user.onboarded
            or not member
            or member.status != "active"
            or (admin and member.role != "Workspace admin")
            or (edit and member.role not in {"Workspace admin", "Agent developer"})
        ):
            audit(
                db, request, "agent.knowledge_access", "denied", user.id, "agent_knowledge", workspace_id=wid
            )
            db.commit()
            raise HTTPException(403, "Agent knowledge access denied")
        agent = db.scalar(
            select(Agent).where(Agent.id == str(aid), Agent.workspace_id == wid, Agent.kind == "native")
        )
        if not agent:
            raise HTTPException(404, "Native agent not found")
        return agent, member

    @router.get("/api/workspaces/{wid}/agents/{aid}/knowledge")
    def options(
        wid: WorkspaceId,
        aid: UUID,
        request: Request,
        limit: int = Query(25, ge=1, le=100),
        offset: int = Query(0, ge=0, le=1000000),
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        agent, member = scope(db, request, user, wid, aid)
        filters = [KnowledgeSource.workspace_id == wid]
        if member.role != "Workspace admin":
            filters.append(
                KnowledgeSource.id.in_(
                    select(KnowledgeGrant.source_id).where(
                        KnowledgeGrant.user_id == user.id, KnowledgeGrant.enabled.is_(True)
                    )
                )
            )
        sources = db.scalars(
            select(KnowledgeSource)
            .where(*filters)
            .order_by(KnowledgeSource.name, KnowledgeSource.id)
            .limit(limit)
            .offset(offset)
        )
        items = []
        for source in sources:
            capability = db.scalar(
                select(AgentKnowledgeGrant).where(
                    AgentKnowledgeGrant.agent_id == agent.id, AgentKnowledgeGrant.source_id == source.id
                )
            )
            reader = db.scalar(
                select(KnowledgeGrant.id).where(
                    KnowledgeGrant.source_id == source.id,
                    KnowledgeGrant.user_id == user.id,
                    KnowledgeGrant.enabled.is_(True),
                )
            )
            items.append(
                {
                    "sourceId": source.id,
                    "name": source.name,
                    "sourceEnabled": source.enabled,
                    "canRead": bool(source.enabled and reader),
                    "grant": {"enabled": capability.enabled, "revision": capability.revision}
                    if capability
                    else None,
                }
            )
        result = {
            "sources": items,
            "total": db.scalar(select(func.count()).select_from(KnowledgeSource).where(*filters)),
            "bindings": agent.configuration.get("knowledge_sources", []),
            "agentRevision": agent.revision,
            "canManage": member.role == "Workspace admin",
            "canEdit": member.role in {"Workspace admin", "Agent developer"}
            and agent.lifecycle != "archived",
        }
        db.commit()
        return result

    @router.put("/api/workspaces/{wid}/agents/{aid}/knowledge/grants/{sid}")
    def grant(
        wid: WorkspaceId,
        aid: UUID,
        sid: UUID,
        body: GrantCapability,
        request: Request,
        response: Response,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        agent, _ = scope(db, request, user, wid, aid, admin=True)
        source = db.scalar(
            select(KnowledgeSource).where(KnowledgeSource.id == str(sid), KnowledgeSource.workspace_id == wid)
        )
        if not source:
            raise HTTPException(404, "Knowledge source not found")
        if body.enabled and (not source.enabled or agent.lifecycle == "archived"):
            raise HTTPException(409, "Enable the source and restore the agent before granting access")
        item = db.scalar(
            select(AgentKnowledgeGrant).where(
                AgentKnowledgeGrant.agent_id == agent.id, AgentKnowledgeGrant.source_id == source.id
            )
        )
        if item:
            if body.expected_revision is None and item.enabled == body.enabled:
                result = {"enabled": item.enabled, "revision": item.revision}
                db.commit()
                return result
            if item.revision != body.expected_revision:
                raise HTTPException(409, "Agent source grant changed. Reload before saving.")
            item.revision += 1
        else:
            if body.expected_revision is not None:
                raise HTTPException(409, "Agent source grant does not exist")
            item = AgentKnowledgeGrant(
                workspace_id=wid, agent_id=agent.id, source_id=source.id, updated_by=user.id
            )
            db.add(item)
            response.status_code = 201
        item.enabled, item.updated_by, item.updated_at = body.enabled, user.id, now()
        db.flush()
        audit(
            db,
            request,
            "agent.knowledge_grant",
            "success",
            user.id,
            agent.id,
            {"source_id": source.id, "enabled": item.enabled, "revision": item.revision},
            workspace_id=wid,
        )
        result = {"enabled": item.enabled, "revision": item.revision}
        db.commit()
        return result

    @router.put("/api/workspaces/{wid}/agents/{aid}/knowledge/bindings")
    def bindings(
        wid: WorkspaceId,
        aid: UUID,
        body: SetBindings,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        agent, _ = scope(db, request, user, wid, aid, edit=True)
        if agent.lifecycle == "archived" or agent.revision != body.expected_revision:
            raise HTTPException(409, "Agent changed or archived. Reload before editing bindings.")
        # Reuse the public configuration validator, including distinct-source and count limits.
        attachments = body.model_dump(mode="json")["knowledge_sources"]
        if len({item["source_id"] for item in attachments}) != len(attachments):
            raise HTTPException(422, "Attach each source once")
        config = NativeConfiguration.model_validate(
            {**agent.configuration, "knowledge_sources": attachments}
        ).model_dump(mode="json")
        validate_attachments(db, wid, user.id, agent.id, config["knowledge_sources"])
        agent.configuration, agent.revision, agent.updated_at = config, agent.revision + 1, now()
        audit(
            db,
            request,
            "agent.knowledge_bound",
            "success",
            user.id,
            agent.id,
            {"source_count": len(config["knowledge_sources"]), "agent_revision": agent.revision},
            workspace_id=wid,
        )
        result = {"agentRevision": agent.revision, "bindings": config["knowledge_sources"]}
        db.commit()
        return result

    return router
