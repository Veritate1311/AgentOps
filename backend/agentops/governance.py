"""Durable exact-action approval for fixed local built-ins; no external invocation."""

import json
from datetime import timedelta
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from jsonschema import Draft202012Validator, ValidationError
from pydantic import Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DBSession

from .agents import StrictModel, fingerprint, timestamp
from .database import get_db
from .knowledge_contracts import safe_text
from .local_tools import execute_builtin
from .model_connections import WorkspaceId
from .models import (
    Agent,
    ApprovalDecision as Decision,
    ApprovalProgress as Progress,
    ApprovalProposal as Proposal,
    Membership,
    Tool,
    ToolGrant,
    ToolVersion,
    User,
    Workspace,
    now,
)
from .tool_contracts import BUILTINS

POLICY = "manual-builtins-v1"
REVIEW_ROLES = {"Workspace admin", "Approver"}
REQUEST_ROLES = {"Workspace admin", "Agent developer"}
OPEN = {"pending", "approved"}
MAX_OPEN_REQUESTER = 20
MAX_OPEN_WORKSPACE = 100
MAX_HISTORY = 10000


class Propose(StrictModel):
    agent_id: UUID
    tool_id: UUID
    arguments: dict = Field(default_factory=dict)
    request_id: UUID


class Action(StrictModel):
    expected_revision: int = Field(ge=1, strict=True)
    action_fingerprint: str = Field(pattern="^[a-f0-9]{64}$")
    request_id: UUID


class Review(Action):
    decision: Literal["approve", "reject"]
    reason: str = Field(default="", max_length=500)
    _reason = field_validator("reason")(safe_text)


class ApprovalRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def bounded(request):
            if request.method in {"POST", "PUT", "PATCH"}:
                parts, size = [], 0
                async for part in request.stream():
                    size += len(part)
                    if size > 128000:
                        raise HTTPException(413, "Approval request exceeds the transport limit")
                    parts.append(part)
                request._body = b"".join(parts)
            try:
                return await handler(request)
            except RequestValidationError:
                raise HTTPException(422, "Invalid approval request. Check field formats and limits.")

        return bounded


def checked_arguments(tool, arguments, byte_limit):
    try:
        size = len(json.dumps(arguments, allow_nan=False, ensure_ascii=False).encode("utf-8"))
        if size > byte_limit:
            raise ValueError()
        Draft202012Validator(tool.input_schema).validate(arguments)
    except (ValueError, TypeError, UnicodeError, RecursionError, ValidationError):
        raise HTTPException(422, "Arguments do not match the built-in schema or current grant limit")


def action_snapshot(proposal):
    return {
        key: getattr(proposal, key)
        for key in (
            "id",
            "workspace_id",
            "requester_id",
            "agent_id",
            "agent_revision",
            "tool_id",
            "tool_version_id",
            "tool_version",
            "grant_id",
            "grant_revision",
            "max_argument_bytes",
            "arguments",
            "policy_version",
        )
    } | {"expires_at": timestamp(proposal.expires_at).isoformat()}


def governance_router(authenticated, audit):
    router = APIRouter(prefix="/api/workspaces/{wid}/governance", route_class=ApprovalRoute)

    def event(db, request, user_id, wid, name, resource, result="success", **details):
        audit(db, request, "approval." + name, result, user_id, resource, details or None, workspace_id=wid)

    def member(db, request, user, wid, create=False, review=False):
        workspace = db.scalar(select(Workspace).where(Workspace.id == wid).with_for_update())
        role = db.scalar(
            select(Membership)
            .where(Membership.workspace_id == wid, Membership.user_id == user.id)
            .execution_options(populate_existing=True)
        )
        if (
            not workspace
            or not user.onboarded
            or not role
            or role.status != "active"
            or (create and role.role not in REQUEST_ROLES)
            or (review and role.role not in REVIEW_ROLES)
        ):
            event(db, request, user.id, wid, "access", "approval_queue", "denied")
            db.commit()
            raise HTTPException(403, "Approval access denied")
        return role

    def live_role(db, uid, wid, allowed):
        user = db.get(User, uid, populate_existing=True)
        role = db.scalar(
            select(Membership)
            .where(Membership.workspace_id == wid, Membership.user_id == uid)
            .execution_options(populate_existing=True)
        )
        return bool(
            user
            and user.active
            and user.onboarded
            and role
            and role.status == "active"
            and role.role in allowed
        )

    def current_tool(db, wid, aid, tid):
        agent = db.scalar(
            select(Agent)
            .where(Agent.id == str(aid), Agent.workspace_id == wid, Agent.kind == "native")
            .execution_options(populate_existing=True)
        )
        tool = db.scalar(
            select(Tool)
            .where(Tool.id == str(tid), Tool.workspace_id == wid)
            .execution_options(populate_existing=True)
        )
        grant = db.scalar(
            select(ToolGrant)
            .where(
                ToolGrant.workspace_id == wid, ToolGrant.agent_id == str(aid), ToolGrant.tool_id == str(tid)
            )
            .execution_options(populate_existing=True)
        )
        if (
            not agent
            or agent.lifecycle == "archived"
            or not tool
            or not tool.enabled
            or not grant
            or not grant.enabled
            or grant.tool_version != tool.version
        ):
            raise HTTPException(
                403, "An enabled native agent, tool and current-version tool grant are required"
            )
        if (
            tool.kind != "builtin"
            or tool.effect != "read_only"
            or tool.configuration.get("operation") not in BUILTINS
        ):
            raise HTTPException(
                422,
                "This approval path supports fixed local built-in tests only; external invocation is pending",
            )
        definition = BUILTINS[tool.configuration["operation"]]
        if tool.input_schema != definition["input"] or tool.output_schema != definition["output"]:
            raise HTTPException(409, "Built-in contract changed")
        return agent, tool, grant

    def context_error(db, proposal, progress):
        if (
            proposal.policy_version != POLICY
            or fingerprint(action_snapshot(proposal)) != proposal.action_fingerprint
        ):
            return "proposal_changed"
        if not live_role(db, proposal.requester_id, proposal.workspace_id, REQUEST_ROLES):
            return "requester_access_changed"
        try:
            agent, tool, grant = current_tool(db, proposal.workspace_id, proposal.agent_id, proposal.tool_id)
        except HTTPException:
            return "tool_access_changed"
        if agent.revision != proposal.agent_revision:
            return "agent_changed"
        if tool.version != proposal.tool_version:
            return "tool_changed"
        if (
            grant.id != proposal.grant_id
            or grant.revision != proposal.grant_revision
            or grant.max_argument_bytes != proposal.max_argument_bytes
        ):
            return "grant_changed"
        if progress.decision_id:
            decision = db.get(Decision, progress.decision_id)
            if (
                not decision
                or decision.proposal_id != proposal.id
                or decision.decision != "approve"
                or decision.action_fingerprint != proposal.action_fingerprint
                or decision.reviewer_id == proposal.requester_id
                or not live_role(db, decision.reviewer_id, proposal.workspace_id, REVIEW_ROLES)
            ):
                return "reviewer_access_changed"
        return ""

    def change(db, request, proposal, progress, status, actor, reason=None):
        progress.status, progress.revision, progress.updated_at = status, progress.revision + 1, now()
        progress.error_code = reason
        event(
            db,
            request,
            actor,
            proposal.workspace_id,
            status,
            proposal.id,
            status,
            reason=reason,
            revision=progress.revision,
        )

    def refresh(db, request, proposal, progress):
        if progress.status not in OPEN:
            return
        if timestamp(proposal.expires_at) <= now():
            change(db, request, proposal, progress, "expired", None, "deadline_elapsed")
        else:
            reason = context_error(db, proposal, progress)
            if reason:
                change(db, request, proposal, progress, "invalidated", None, reason)

    def visible(uid, role):
        return [] if role in REVIEW_ROLES else [Proposal.requester_id == uid]

    def refresh_queue(db, request, user, wid, role):
        # Admission bounds open rows to 100 per workspace; reconcile before filters/counts.
        rows = db.execute(
            select(Proposal, Progress)
            .join(Progress, Progress.proposal_id == Proposal.id)
            .where(Proposal.workspace_id == wid, Progress.status.in_(OPEN))
        )
        for proposal, progress in rows:
            refresh(db, request, proposal, progress)
        db.flush()

    def find(db, request, user, wid, pid, role):
        row = db.execute(
            select(Proposal, Progress)
            .join(Progress, Progress.proposal_id == Proposal.id)
            .where(Proposal.id == str(pid), Proposal.workspace_id == wid, *visible(user.id, role))
        ).first()
        if not row:
            raise HTTPException(404, "Approval request not found")
        refresh(db, request, *row)
        return row

    def dto(db, proposal, progress, user, role, detail=False):
        decision = db.get(Decision, progress.decision_id) if progress.decision_id else None
        result = {
            "id": proposal.id,
            "agentId": proposal.agent_id,
            "agentName": proposal.agent_name,
            "agentRevision": proposal.agent_revision,
            "toolId": proposal.tool_id,
            "toolName": proposal.tool_name,
            "toolVersion": proposal.tool_version,
            "requesterId": proposal.requester_id,
            "isRequester": proposal.requester_id == user.id,
            "status": progress.status,
            "revision": progress.revision,
            "errorCode": progress.error_code,
            "createdAt": timestamp(proposal.created_at),
            "expiresAt": timestamp(proposal.expires_at),
            "canReview": role in REVIEW_ROLES
            and user.id != proposal.requester_id
            and progress.status == "pending",
            "canResume": user.id == proposal.requester_id
            and role in REQUEST_ROLES
            and progress.status == "approved",
            "canCancel": user.id == proposal.requester_id and progress.status in OPEN,
        }
        if detail:
            requester = db.get(User, proposal.requester_id)
            reviewer = db.get(User, decision.reviewer_id) if decision else None
            result |= {
                "requesterName": requester.name if requester else "Former member",
                "arguments": proposal.arguments,
                "actionFingerprint": proposal.action_fingerprint,
                "policyVersion": proposal.policy_version,
                "grantRevision": proposal.grant_revision,
                "maxArgumentBytes": proposal.max_argument_bytes,
                "decision": {
                    "decision": decision.decision,
                    "reason": decision.reason,
                    "reviewerId": decision.reviewer_id,
                    "reviewerName": reviewer.name if reviewer else "Former reviewer",
                    "decidedAt": timestamp(decision.created_at),
                }
                if decision
                else None,
                "result": progress.result,
            }
        return result

    def conflict(db, detail):
        db.commit()  # Preserve expiry/invalidation reconciliation even when the attempted action is denied.
        raise HTTPException(409, detail)

    def check_deadline(db, request, proposal, progress):
        if progress.status in OPEN and timestamp(proposal.expires_at) <= now():
            change(db, request, proposal, progress, "expired", None, "deadline_elapsed")
            conflict(db, "Approval deadline elapsed")

    def verify_proof(db, request, user, wid, proposal, supplied):
        if supplied != proposal.action_fingerprint:
            event(
                db, request, user.id, wid, "action_denied", proposal.id, "denied", reason="proposal_mismatch"
            )
            conflict(db, "Proposed action does not match")

    @router.get("/approvals")
    def queue(
        wid: WorkspaceId,
        request: Request,
        status: str | None = Query(
            None, pattern="^(pending|approved|rejected|expired|cancelled|invalidated|completed|failed)$"
        ),
        limit: int = Query(25, ge=1, le=100),
        offset: int = Query(0, ge=0, le=1000000),
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        role = member(db, request, user, wid)
        refresh_queue(db, request, user, wid, role.role)
        filters = [Proposal.workspace_id == wid, *visible(user.id, role.role)]
        if status:
            filters.append(Progress.status == status)
        query = select(Proposal, Progress).join(Progress, Progress.proposal_id == Proposal.id).where(*filters)
        rows = db.execute(query.order_by(Proposal.created_at.desc(), Proposal.id).limit(limit).offset(offset))
        result = {
            "approvals": [dto(db, p, s, user, role.role) for p, s in rows],
            "total": db.scalar(
                select(func.count())
                .select_from(Proposal)
                .join(Progress, Progress.proposal_id == Proposal.id)
                .where(*filters)
            ),
            "canRequest": role.role in REQUEST_ROLES,
            "canReview": role.role in REVIEW_ROLES,
            "policyVersion": POLICY,
        }
        db.commit()
        return result

    @router.post("/approvals", status_code=201)
    def propose(
        wid: WorkspaceId,
        body: Propose,
        request: Request,
        response: Response,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        role = member(db, request, user, wid, create=True)
        refresh_queue(db, request, user, wid, role.role)
        try:
            agent, tool, grant = current_tool(db, wid, body.agent_id, body.tool_id)
            checked_arguments(tool, body.arguments, grant.max_argument_bytes)
        except HTTPException as error:
            event(
                db,
                request,
                user.id,
                wid,
                "request_denied",
                "approval_queue",
                "denied",
                tool_id=str(body.tool_id),
                agent_id=str(body.agent_id),
                status_code=error.status_code,
            )
            db.commit()
            raise
        creation = fingerprint(body.model_dump(mode="json", exclude={"request_id"}))
        old = db.scalar(
            select(Proposal).where(
                Proposal.workspace_id == wid,
                Proposal.requester_id == user.id,
                Proposal.request_key == str(body.request_id),
            )
        )
        if old:
            if old.creation_fingerprint != creation:
                conflict(db, "Proposal request already used")
            progress = db.get(Progress, old.id)
            refresh(db, request, old, progress)
            response.status_code = 200
            result = dto(db, old, progress, user, role.role, True)
            db.commit()
            return result
        total = db.scalar(select(func.count()).select_from(Proposal).where(Proposal.workspace_id == wid))
        count = (
            select(func.count())
            .select_from(Proposal)
            .join(Progress, Progress.proposal_id == Proposal.id)
            .where(Proposal.workspace_id == wid, Progress.status.in_(OPEN))
        )
        if (
            total >= MAX_HISTORY
            or db.scalar(count) >= MAX_OPEN_WORKSPACE
            or db.scalar(count.where(Proposal.requester_id == user.id)) >= MAX_OPEN_REQUESTER
        ):
            conflict(db, "Approval request capacity reached")
        version = db.scalar(
            select(ToolVersion).where(ToolVersion.tool_id == tool.id, ToolVersion.number == tool.version)
        )
        if not version:
            conflict(db, "Saved tool version is unavailable")
        created = now()
        proposal = Proposal(
            id=str(uuid4()),
            workspace_id=wid,
            requester_id=user.id,
            agent_id=agent.id,
            agent_revision=agent.revision,
            agent_name=agent.name,
            tool_id=tool.id,
            tool_version_id=version.id,
            tool_version=tool.version,
            tool_name=tool.name,
            grant_id=grant.id,
            grant_revision=grant.revision,
            max_argument_bytes=grant.max_argument_bytes,
            arguments=body.arguments,
            policy_version=POLICY,
            created_at=created,
            expires_at=created + timedelta(hours=1),
            request_key=str(body.request_id),
            creation_fingerprint=creation,
        )
        proposal.action_fingerprint = fingerprint(action_snapshot(proposal))
        db.add(proposal)
        db.flush()
        progress = Progress(proposal_id=proposal.id)
        db.add(progress)
        db.flush()
        event(
            db,
            request,
            user.id,
            wid,
            "requested",
            proposal.id,
            source="local_builtin",
            tool_id=tool.id,
            agent_id=agent.id,
        )
        result = dto(db, proposal, progress, user, role.role, True)
        db.commit()
        return result

    @router.get("/approvals/{pid}")
    def detail(
        wid: WorkspaceId,
        pid: UUID,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        role = member(db, request, user, wid)
        proposal, progress = find(db, request, user, wid, pid, role.role)
        result = dto(db, proposal, progress, user, role.role, True)
        db.commit()
        return result

    @router.post("/approvals/{pid}/decision")
    def decide(
        wid: WorkspaceId,
        pid: UUID,
        body: Review,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        role = member(db, request, user, wid, review=True)
        proposal, progress = find(db, request, user, wid, pid, role.role)
        if proposal.requester_id == user.id:
            event(db, request, user.id, wid, "decision", proposal.id, "denied", reason="self_approval")
            db.commit()
            raise HTTPException(403, "A different authorized reviewer must decide this request")
        verify_proof(db, request, user, wid, proposal, body.action_fingerprint)
        mark = fingerprint(body.model_dump(mode="json", exclude={"request_id"}))
        existing = db.scalar(select(Decision).where(Decision.proposal_id == proposal.id))
        if existing:
            if (
                existing.reviewer_id != user.id
                or existing.request_key != str(body.request_id)
                or existing.fingerprint != mark
            ):
                conflict(db, "This request already has an immutable decision")
        else:
            if progress.status != "pending" or progress.revision != body.expected_revision:
                conflict(db, "Request changed or is no longer pending")
            if body.decision == "reject" and not body.reason:
                raise HTTPException(422, "Provide a reason for rejection")
            check_deadline(db, request, proposal, progress)
            decision = Decision(
                proposal_id=proposal.id,
                reviewer_id=user.id,
                decision=body.decision,
                reason=body.reason,
                action_fingerprint=proposal.action_fingerprint,
                request_key=str(body.request_id),
                fingerprint=mark,
            )
            db.add(decision)
            db.flush()
            progress.decision_id = decision.id
            change(
                db,
                request,
                proposal,
                progress,
                "approved" if body.decision == "approve" else "rejected",
                user.id,
            )
        result = dto(db, proposal, progress, user, role.role, True)
        db.commit()
        return result

    @router.post("/approvals/{pid}/cancel")
    def cancel(
        wid: WorkspaceId,
        pid: UUID,
        body: Action,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        role = member(db, request, user, wid)
        proposal, progress = find(db, request, user, wid, pid, role.role)
        if proposal.requester_id != user.id:
            raise HTTPException(403, "Only the requester can withdraw this proposal")
        verify_proof(db, request, user, wid, proposal, body.action_fingerprint)
        if progress.status != "cancelled":
            if progress.status not in OPEN or progress.revision != body.expected_revision:
                conflict(db, "Request changed or cannot be withdrawn")
            check_deadline(db, request, proposal, progress)
            change(db, request, proposal, progress, "cancelled", user.id)
        result = dto(db, proposal, progress, user, role.role, True)
        db.commit()
        return result

    @router.post("/approvals/{pid}/resume")
    def resume(
        wid: WorkspaceId,
        pid: UUID,
        body: Action,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        role = member(db, request, user, wid, create=True)
        proposal, progress = find(db, request, user, wid, pid, role.role)
        if proposal.requester_id != user.id:
            raise HTTPException(403, "Only the requester may resume this exact action")
        verify_proof(db, request, user, wid, proposal, body.action_fingerprint)
        reason = context_error(db, proposal, progress)
        if reason:
            conflict(db, "Action context changed. Create a new request.")
        mark = fingerprint(body.model_dump(mode="json", exclude={"request_id"}))
        if progress.status in {"completed", "failed"}:
            if progress.resume_request_key != str(body.request_id) or progress.resume_fingerprint != mark:
                conflict(db, "Approval was already consumed")
        else:
            if progress.status != "approved" or progress.revision != body.expected_revision:
                conflict(db, "A current, unexpired approval is required")
            _, tool, grant = current_tool(db, wid, proposal.agent_id, proposal.tool_id)
            checked_arguments(tool, proposal.arguments, grant.max_argument_bytes)
            check_deadline(db, request, proposal, progress)
            progress.resume_request_key, progress.resume_fingerprint = str(body.request_id), mark
            try:
                result = execute_builtin(tool.configuration["operation"], proposal.arguments)
                Draft202012Validator(tool.output_schema).validate(result)
            except Exception:
                change(db, request, proposal, progress, "failed", user.id, "builtin_failed")
            else:
                progress.result = result
                change(db, request, proposal, progress, "completed", user.id)
        result = dto(db, proposal, progress, user, role.role, True)
        db.commit()
        return result

    return router
