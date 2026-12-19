"""Workspace dashboard and read-only, explicitly scoped audit evidence."""

from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session as DBSession

from .database import get_db
from .models import AuditEvent, Membership, User, Workspace, WorkspaceInvitation, now


def identifier(value):
    try:
        return str(UUID(str(value))) if value else None
    except (ValueError, TypeError):
        return None


def event_json(event, actor):
    # Never serialize arbitrary details, provider payloads, email addresses, prompts or secrets.
    details = event.details if isinstance(event.details, dict) else {}
    roles = {"Workspace admin", "Agent developer", "Approver", "Viewer"}
    statuses = {"active", "pending", "denied", "revoked"}
    changes = {}
    fields = set()
    for side in ("before", "after"):
        source = details.get(side)
        if not isinstance(source, dict):
            continue
        fields.update(k for k in source if k in {"name", "description", "role", "status"})
        changes[side] = {
            k: v
            for k, v in source.items()
            if (k == "role" and isinstance(v, str) and v in roles)
            or (k == "status" and isinstance(v, str) and v in statuses)
        }
    references = {k: identifier(details.get(k)) for k in ("membership_id", "invitation_id", "user_id")}
    return {
        "id": event.id,
        "workspaceId": event.workspace_id,
        "createdAt": event.created_at.replace(tzinfo=timezone.utc)
        if event.created_at.tzinfo is None
        else event.created_at,
        "actorId": identifier(event.actor_id),
        "actorName": actor.name if actor else "System" if not event.actor_id else "Former user",
        "action": event.action,
        "result": event.result,
        "resourceId": identifier(event.resource),
        "correlationId": identifier(event.correlation_id),
        "changes": changes,
        "fieldsChanged": sorted(fields),
        "references": {k: v for k, v in references.items() if v},
    }


def activity_router(authenticated, audit):
    router = APIRouter()

    def require_workspace(db, request, user, wid, admin=False):
        w = db.get(Workspace, wid)
        m = db.scalar(
            select(Membership).where(
                Membership.workspace_id == wid, Membership.user_id == user.id, Membership.status == "active"
            )
        )
        if not user.onboarded or not w or not m or (admin and m.role != "Workspace admin"):
            audit(
                db,
                request,
                "audit.read" if admin else "workspace.dashboard",
                "denied",
                user.id,
                "workspace_access",
                workspace_id=wid,
            )
            db.commit()
            raise HTTPException(403, "Workspace audit access denied" if admin else "Workspace access denied")
        return w, m

    @router.get("/api/workspaces/{wid}/dashboard")
    def dashboard(wid: str, request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)):
        w, m = require_workspace(db, request, user, wid)
        admin = m.role == "Workspace admin"
        current = now()
        members = db.scalar(
            select(func.count())
            .select_from(Membership)
            .join(User, Membership.user_id == User.id)
            .where(Membership.workspace_id == wid, Membership.status == "active", User.active.is_(True))
        )
        pending, attention, recent = None, None, []
        if admin:
            active_invites = [
                WorkspaceInvitation.workspace_id == wid,
                WorkspaceInvitation.status == "pending",
                WorkspaceInvitation.expires_at > current,
            ]
            pending = db.scalar(select(func.count()).select_from(WorkspaceInvitation).where(*active_invites))
            attention = db.scalar(
                select(func.count())
                .select_from(WorkspaceInvitation)
                .where(
                    *active_invites, WorkspaceInvitation.email_status.in_(["failed", "unknown", "restricted"])
                )
            )
            rows = db.execute(
                select(AuditEvent, User)
                .outerjoin(User, User.id == AuditEvent.actor_id)
                .where(AuditEvent.workspace_id == wid, AuditEvent.created_at >= current - timedelta(days=7))
                .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
                .limit(5)
            ).all()
            recent = [event_json(e, actor) for e, actor in rows]
        result = {
            "workspaceId": w.id,
            "activeMembers": members,
            "pendingInvitations": pending,
            "invitationsNeedingAttention": attention,
            "recentActivity": recent,
            "canViewAudit": admin,
            "asOf": current,
        }
        db.commit()
        return result

    @router.get("/api/workspaces/{wid}/audit")
    def events(
        wid: str,
        request: Request,
        limit: int = Query(25, ge=1, le=100),
        cursor: UUID | None = None,
        action: str | None = Query(None, max_length=60),
        result: str | None = Query(None, max_length=30),
        since: datetime | None = None,
        until: datetime | None = None,
        correlation_id: UUID | None = None,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        require_workspace(db, request, user, wid, admin=True)
        if any(d is not None and d.tzinfo is None for d in (since, until)):
            raise HTTPException(422, "Date filters must include a timezone")
        if since and until and since > until:
            raise HTTPException(422, "Start date must precede end date")
        conditions = [AuditEvent.workspace_id == wid]
        if action:
            conditions.append(AuditEvent.action == action)
        if result:
            conditions.append(AuditEvent.result == result)
        if since:
            conditions.append(AuditEvent.created_at >= since)
        if until:
            conditions.append(AuditEvent.created_at <= until)
        if correlation_id:
            conditions.append(AuditEvent.correlation_id == str(correlation_id))
        if cursor:
            previous = db.scalar(select(AuditEvent).where(*conditions, AuditEvent.id == str(cursor)))
            if not previous:
                raise HTTPException(422, "Reset pagination after changing filters")
            conditions.append(
                or_(
                    AuditEvent.created_at < previous.created_at,
                    and_(AuditEvent.created_at == previous.created_at, AuditEvent.id < previous.id),
                )
            )
        rows = db.execute(
            select(AuditEvent, User)
            .outerjoin(User, User.id == AuditEvent.actor_id)
            .where(*conditions)
            .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
            .limit(limit + 1)
        ).all()
        payload = {
            "events": [event_json(e, actor) for e, actor in rows[:limit]],
            "nextCursor": rows[limit - 1][0].id if len(rows) > limit else None,
        }
        db.commit()
        return payload

    @router.get("/api/workspaces/{wid}/audit/{eid}")
    def event_detail(
        wid: str, eid: UUID, request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)
    ):
        require_workspace(db, request, user, wid, admin=True)
        row = db.execute(
            select(AuditEvent, User)
            .outerjoin(User, User.id == AuditEvent.actor_id)
            .where(AuditEvent.workspace_id == wid, AuditEvent.id == str(eid))
        ).first()
        if not row:
            raise HTTPException(404, "Audit event not found")
        result = event_json(*row)
        db.commit()
        return result

    return router
