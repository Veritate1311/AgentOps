"""Workspace administration, scoped membership and action-level permissions."""

from datetime import timedelta, timezone
import re

import hashlib
import json
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DBSession

from .database import get_db
from .config import settings
from . import email_delivery
from .models import Identity, Membership, PlatformAdmin, User, Workspace, WorkspaceInvitation, now

Role = Literal["Workspace admin", "Agent developer", "Approver", "Viewer"]
Status = Literal["active", "pending", "denied", "revoked"]
ROLES = ["Workspace admin", "Agent developer", "Approver", "Viewer"]


class WorkspaceFields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=1000)

    @field_validator("name", "description", mode="before")
    @classmethod
    def strip_text(cls, value):
        return value.strip() if isinstance(value, str) else value


class CreateWorkspace(WorkspaceFields):
    administrator_id: UUID | None = None
    request_id: UUID


class AddMember(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: UUID
    role: Role = "Viewer"


class InviteMember(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=320)
    role: Role = "Viewer"

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        value = value.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("Enter a valid email address")
        return value


def invitation_active(invite):
    expiry = invite.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    return invite.status == "pending" and expiry > now()


def invitation_json(invite, workspace):
    return {
        "id": invite.id,
        "workspaceId": workspace.id,
        "workspaceName": workspace.name,
        "email": invite.email,
        "role": invite.role,
        "status": "expired"
        if invite.status == "pending" and not invitation_active(invite)
        else invite.status,
        "expiresAt": invite.expires_at,
        "emailStatus": invite.email_status,
        "emailErrorCode": invite.email_error_code,
        "emailLastAttemptAt": invite.email_last_attempt_at,
    }


class UpdateMember(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Role
    status: Status


def is_platform_admin(db, user):
    return db.get(PlatformAdmin, user.id) is not None


def member_for(db, user_id, workspace_id):
    return db.scalar(
        select(Membership)
        .where(Membership.user_id == user_id, Membership.workspace_id == workspace_id)
        .execution_options(populate_existing=True)
    )


def member_json(member, user):
    return {
        "id": member.id,
        "userId": user.id,
        "name": user.name,
        "email": user.email,
        "role": member.role,
        "status": member.status,
        "accountActive": user.active,
    }


def workspace_json(workspace, member, admin):
    active = member is not None and member.status == "active"
    return {
        "id": workspace.id,
        "name": workspace.name,
        "description": workspace.description,
        "createdAt": workspace.created_at,
        "role": member.role if active else None,
        "canEnter": active,
        "canManage": admin or (active and member.role == "Workspace admin"),
        "canViewAudit": bool(active and member.role == "Workspace admin"),
    }


def workspace_router(authenticated, audit):
    router = APIRouter()

    def deny(db, request, user, action, status=403, message="Workspace access denied", workspace_id=None):
        audit(db, request, action, "denied", user.id, "workspace_administration", workspace_id=workspace_id)
        db.commit()
        raise HTTPException(status, message)

    def platform_required(db, request, user, action):
        if not user.onboarded or not is_platform_admin(db, user):
            deny(db, request, user, action)

    def workspace_required(db, request, user, wid, action, manage=False, lock=False):
        # Serialize *all* membership changes on the parent workspace before reading authority.
        stmt = select(Workspace).where(Workspace.id == wid).execution_options(populate_existing=True)
        if lock:
            stmt = stmt.with_for_update()
        workspace = db.scalar(stmt)
        member = member_for(db, user.id, wid) if workspace else None
        admin = is_platform_admin(db, user)
        can_enter = member and member.status == "active"
        can_manage = admin or (can_enter and member.role == "Workspace admin")
        if not user.onboarded or not workspace or not (can_manage if manage else can_enter or admin):
            deny(db, request, user, action, workspace_id=wid)
        return workspace, member, admin

    def ready_user(db, uid):
        target = db.get(User, uid)
        if target is None or not target.active or not target.onboarded:
            raise HTTPException(422, "Choose an active user who has completed their profile")
        return target

    def lookup(db, email):
        # Exact lookup only; no global directory browsing or partial email enumeration.
        users = list(
            db.scalars(
                select(User)
                .where(
                    func.lower(User.email) == email.strip().lower(),
                    User.active.is_(True),
                    User.onboarded.is_(True),
                )
                .order_by(User.id)
                .limit(20)
            )
        )
        return {
            "users": [
                {
                    "id": u.id,
                    "name": u.name,
                    "email": u.email,
                    "providers": list(
                        db.scalars(select(Identity.provider).where(Identity.user_id == u.id).distinct())
                    ),
                }
                for u in users
            ]
        }

    def deliver_invitation(wid, iid, request, user, db):
        cfg = settings()
        w, _, _ = workspace_required(db, request, user, wid, "invitation.email", manage=True, lock=True)
        i = db.scalar(
            select(WorkspaceInvitation)
            .where(WorkspaceInvitation.id == iid, WorkspaceInvitation.workspace_id == wid)
            .execution_options(populate_existing=True)
        )
        if not i or not invitation_active(i):
            raise HTTPException(409, "Only pending, unexpired invitations can be emailed")
        if cfg.email_delivery_mode == "disabled":
            # Do not erase the last known result if configuration is later disabled.
            result = invitation_json(i, w)
            db.commit()
            return result
        if cfg.email_delivery_mode == "resend_test" and i.email != cfg.resend_test_recipient:
            if not i.email_attempt_key:
                i.email_status = "restricted"
            i.email_error_code = "test_recipient_only"
            audit(
                db,
                request,
                "invitation.email",
                "restricted",
                user.id,
                wid,
                {"invitation_id": i.id, "reason": "test_recipient_only"},
                workspace_id=wid,
            )
            result = invitation_json(i, w)
            db.commit()
            return result
        current = now()

        def aware(value):
            return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value

        if i.email_last_attempt_at and (current - aware(i.email_last_attempt_at)).total_seconds() < 60:
            raise HTTPException(429, "Wait 60 seconds before emailing this invitation again")
        recent = db.scalar(
            select(func.count())
            .select_from(WorkspaceInvitation)
            .where(
                WorkspaceInvitation.workspace_id == wid,
                WorkspaceInvitation.email_last_attempt_at > current - timedelta(minutes=1),
            )
        )
        if recent >= 10:
            raise HTTPException(429, "Workspace email limit reached; retry in a minute")
        if i.email_status in {"unknown", "sending"}:
            if not i.email_started_at or current - aware(i.email_started_at) >= timedelta(hours=23):
                raise HTTPException(
                    409,
                    "Email result is unknown. Check Resend before recreating the invitation; the safe retry window has ended.",
                )
        else:
            i.email_attempt_key = str(uuid4())
            i.email_payload = email_delivery.invitation_payload(cfg, i, w)
            i.email_started_at = current
            i.email_provider_id = None
        i.email_status, i.email_error_code = "sending", None
        i.email_last_attempt_at = current
        # Persist the immutable payload/key before external I/O. A crash can be retried safely.
        db.commit()
        w, _, _ = workspace_required(db, request, user, wid, "invitation.email", manage=True, lock=True)
        db.refresh(i)
        db.refresh(user)
        if not user.active or not invitation_active(i):
            raise HTTPException(409, "Invitation or account is no longer active")
        # Serialize delivery/revocation within this workspace; transport has a bounded timeout.
        delivery = email_delivery.send_email(cfg, i.email_payload, i.email_attempt_key)
        i.email_status, i.email_provider_id, i.email_error_code = (
            delivery.status,
            delivery.provider_id,
            delivery.error_code,
        )
        audit(
            db,
            request,
            "invitation.email",
            delivery.status,
            user.id,
            wid,
            {
                "invitation_id": i.id,
                "provider": "resend",
                "provider_id": delivery.provider_id,
                "error_code": delivery.error_code,
            },
            workspace_id=wid,
        )
        result = invitation_json(i, w)
        db.commit()
        return result

    @router.get("/api/me/permissions")
    def permissions(request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)):
        admin = user.onboarded and is_platform_admin(db, user)
        memberships = list(
            db.scalars(select(Membership).where(Membership.user_id == user.id, Membership.status == "active"))
        )
        db.commit()
        return {
            "platformAdmin": admin,
            "canCreateWorkspace": user.onboarded,
            "workspaceRoles": ROLES,
            "workspaces": [
                {"workspaceId": m.workspace_id, "role": m.role, "canManage": m.role == "Workspace admin"}
                for m in memberships
            ],
        }

    @router.get("/api/admin/users")
    def platform_lookup(
        request: Request,
        email: str = Query(min_length=3, max_length=320),
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        platform_required(db, request, user, "workspace.user_lookup")
        result = lookup(db, email)
        audit(db, request, "workspace.user_lookup", "success", user.id, "registered_users")
        db.commit()
        return result

    @router.get("/api/admin/workspaces")
    def platform_workspaces(request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)):
        platform_required(db, request, user, "workspace.list_admin")
        items = list(db.scalars(select(Workspace).order_by(Workspace.created_at.desc(), Workspace.id)))
        result = {"workspaces": [workspace_json(w, member_for(db, user.id, w.id), True) for w in items]}
        db.commit()
        return result

    @router.post("/api/workspaces", status_code=201)
    def create(
        body: CreateWorkspace,
        request: Request,
        response: Response,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        if not user.onboarded:
            deny(db, request, user, "workspace.create", message="Complete your profile first")
        platform_admin = is_platform_admin(db, user)
        administrator_id = str(body.administrator_id) if body.administrator_id else user.id
        # Creating a workspace is an explicit action, not an automatic login privilege.
        # Ordinary users can create their own workspace, never appoint someone else at creation.
        if administrator_id != user.id and not platform_admin:
            deny(db, request, user, "workspace.create")
        key = str(body.request_id)
        fingerprint = hashlib.sha256(
            json.dumps(
                {
                    "name": body.name,
                    "description": body.description,
                    "administrator": administrator_id,
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()

        def replay(existing):
            if existing.created_by != user.id or existing.creation_fingerprint != fingerprint:
                deny(db, request, user, "workspace.create", 409, "Creation request has already been used")
            response.status_code = 200
            result = workspace_json(existing, member_for(db, user.id, existing.id), platform_admin)
            db.commit()
            return result

        existing = db.scalar(select(Workspace).where(Workspace.creation_key == key))
        if existing:
            return replay(existing)
        target = ready_user(db, administrator_id)
        workspace = Workspace(
            name=body.name,
            description=body.description,
            created_by=user.id,
            creation_key=key,
            creation_fingerprint=fingerprint,
        )
        try:
            db.add(workspace)
            db.flush()
            db.add(
                Membership(
                    workspace_id=workspace.id, user_id=target.id, role="Workspace admin", status="active"
                )
            )
            audit(
                db,
                request,
                "workspace.create",
                "success",
                user.id,
                workspace.id,
                {"workspace_id": workspace.id, "administrator_id": target.id},
                workspace_id=workspace.id,
            )
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = db.scalar(select(Workspace).where(Workspace.creation_key == key))
            if existing:
                return replay(existing)
            raise HTTPException(409, "Workspace could not be created; retry the request")
        return workspace_json(workspace, member_for(db, user.id, workspace.id), platform_admin)

    @router.get("/api/workspaces/{wid}")
    def summary(wid: str, request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)):
        w, m, a = workspace_required(db, request, user, wid, "workspace.read")
        result = workspace_json(w, m, a)
        db.commit()
        return result

    @router.patch("/api/workspaces/{wid}")
    def update(
        wid: str,
        body: WorkspaceFields,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        w, m, a = workspace_required(db, request, user, wid, "workspace.update", manage=True, lock=True)
        old = {"name": w.name, "description": w.description}
        w.name, w.description = body.name, body.description
        audit(
            db,
            request,
            "workspace.update",
            "success",
            user.id,
            w.id,
            {"workspace_id": w.id, "before": old, "after": body.model_dump()},
            workspace_id=w.id,
        )
        db.commit()
        return workspace_json(w, m, a)

    @router.get("/api/workspaces/{wid}/members")
    def members(wid: str, request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)):
        workspace_required(db, request, user, wid, "membership.list", manage=True)
        rows = db.execute(
            select(Membership, User)
            .join(User, Membership.user_id == User.id)
            .where(Membership.workspace_id == wid)
            .order_by(User.name, User.id)
        ).all()
        result = {"members": [member_json(m, u) for m, u in rows]}
        db.commit()
        return result

    @router.get("/api/workspaces/{wid}/eligible-users")
    def scoped_lookup(
        wid: str,
        request: Request,
        email: str = Query(min_length=3, max_length=320),
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        workspace_required(db, request, user, wid, "membership.lookup", manage=True)
        result = lookup(db, email)
        audit(db, request, "membership.lookup", "success", user.id, wid, workspace_id=wid)
        db.commit()
        return result

    @router.post("/api/workspaces/{wid}/members", status_code=201)
    def add(
        wid: str,
        body: AddMember,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        workspace_required(db, request, user, wid, "membership.add", manage=True, lock=True)
        target = ready_user(db, str(body.user_id))
        if member_for(db, target.id, wid):
            raise HTTPException(409, "This user already has a membership; edit their existing access")
        member = Membership(workspace_id=wid, user_id=target.id, role=body.role, status="active")
        db.add(member)
        db.flush()
        audit(
            db,
            request,
            "membership.add",
            "success",
            user.id,
            wid,
            {
                "workspace_id": wid,
                "membership_id": member.id,
                "user_id": target.id,
                "role": body.role,
                "status": "active",
            },
            workspace_id=wid,
        )
        db.commit()
        return member_json(member, target)

    @router.patch("/api/workspaces/{wid}/members/{mid}")
    def change(
        wid: str,
        mid: str,
        body: UpdateMember,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        workspace_required(db, request, user, wid, "membership.change", manage=True, lock=True)
        member = db.scalar(
            select(Membership)
            .where(Membership.id == mid, Membership.workspace_id == wid)
            .execution_options(populate_existing=True)
        )
        if not member:
            raise HTTPException(404, "Membership not found")
        target = db.get(User, member.user_id)
        if body.status == "active":
            ready_user(db, target.id)
        removes_admin = (
            member.role == "Workspace admin"
            and member.status == "active"
            and target.active
            and (body.role != "Workspace admin" or body.status != "active")
        )
        if removes_admin:
            count = db.scalar(
                select(func.count())
                .select_from(Membership)
                .join(User, Membership.user_id == User.id)
                .where(
                    Membership.workspace_id == wid,
                    Membership.role == "Workspace admin",
                    Membership.status == "active",
                    User.active.is_(True),
                )
            )
            if count <= 1:
                audit(
                    db, request, "membership.change", "last_admin_protected", user.id, wid, workspace_id=wid
                )
                db.commit()
                raise HTTPException(
                    409, "Assign another active workspace administrator before changing this access"
                )
        before = {"role": member.role, "status": member.status}
        member.role, member.status = body.role, body.status
        audit(
            db,
            request,
            "membership.change",
            "success",
            user.id,
            wid,
            {
                "workspace_id": wid,
                "membership_id": member.id,
                "user_id": target.id,
                "before": before,
                "after": body.model_dump(),
            },
            workspace_id=wid,
        )
        db.commit()
        return member_json(member, target)

    @router.post("/api/workspaces/{wid}/invitations", status_code=201)
    def invite(
        wid: str,
        body: InviteMember,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        w, _, _ = workspace_required(db, request, user, wid, "invitation.create", manage=True, lock=True)
        existing_member = db.scalar(
            select(Membership)
            .join(User, Membership.user_id == User.id)
            .where(Membership.workspace_id == wid, func.lower(User.email) == body.email)
        )
        if existing_member:
            raise HTTPException(409, "This person already has a membership; edit their existing access")
        previous = list(
            db.scalars(
                select(WorkspaceInvitation).where(
                    WorkspaceInvitation.workspace_id == wid,
                    WorkspaceInvitation.email == body.email,
                    WorkspaceInvitation.status == "pending",
                )
            )
        )
        if any(invitation_active(i) for i in previous):
            raise HTTPException(
                409, "A pending invitation already exists. Revoke it before changing the role."
            )
        for i in previous:
            i.status = "revoked"
        item = WorkspaceInvitation(
            workspace_id=wid,
            email=body.email,
            role=body.role,
            invited_by=user.id,
            expires_at=now() + timedelta(days=7),
        )
        db.add(item)
        db.flush()
        audit(
            db,
            request,
            "invitation.create",
            "success",
            user.id,
            wid,
            {"invitation_id": item.id, "role": item.role, "delivery": "in_app"},
            workspace_id=wid,
        )
        db.commit()
        try:
            return deliver_invitation(wid, item.id, request, user, db)
        except HTTPException as exc:
            if exc.status_code != 429:
                raise
            # Creation succeeded even when the workspace delivery budget is exhausted.
            db.refresh(item)
            item.email_status, item.email_error_code = "failed", "email_rate_limited"
            audit(
                db,
                request,
                "invitation.email",
                "rate_limited",
                user.id,
                wid,
                {"invitation_id": item.id},
                workspace_id=wid,
            )
            result = invitation_json(item, w)
            db.commit()
            return result

    @router.get("/api/workspaces/{wid}/invitations")
    def invitations(wid: str, request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)):
        w, _, _ = workspace_required(db, request, user, wid, "invitation.list", manage=True)
        result = {
            "emailMode": settings().email_delivery_mode,
            "invitations": [
                invitation_json(i, w)
                for i in db.scalars(
                    select(WorkspaceInvitation)
                    .where(WorkspaceInvitation.workspace_id == wid)
                    .order_by(WorkspaceInvitation.created_at.desc())
                )
            ],
        }
        db.commit()
        return result

    @router.post("/api/workspaces/{wid}/invitations/{iid}/send-email")
    def send_invitation(
        wid: str, iid: str, request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)
    ):
        return deliver_invitation(wid, iid, request, user, db)

    @router.post("/api/workspaces/{wid}/invitations/{iid}/revoke")
    def revoke_invitation(
        wid: str, iid: str, request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)
    ):
        w, _, _ = workspace_required(db, request, user, wid, "invitation.revoke", manage=True, lock=True)
        i = db.scalar(
            select(WorkspaceInvitation).where(
                WorkspaceInvitation.id == iid, WorkspaceInvitation.workspace_id == wid
            )
        )
        if not i or i.status != "pending":
            raise HTTPException(409, "No pending invitation found")
        i.status = "revoked"
        audit(
            db,
            request,
            "invitation.revoke",
            "success",
            user.id,
            wid,
            {"invitation_id": iid},
            workspace_id=wid,
        )
        result = invitation_json(i, w)
        db.commit()
        return result

    @router.get("/api/me/invitations")
    def my_invitations(request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)):
        if not user.onboarded:
            raise HTTPException(403, "Complete your profile first")
        rows = db.execute(
            select(WorkspaceInvitation, Workspace)
            .join(Workspace, WorkspaceInvitation.workspace_id == Workspace.id)
            .where(
                WorkspaceInvitation.email == (user.email or "").lower(),
                WorkspaceInvitation.status == "pending",
            )
        ).all()
        result = {"invitations": [invitation_json(i, w) for i, w in rows if invitation_active(i)]}
        db.commit()
        return result

    @router.post("/api/me/invitations/{iid}/accept")
    def accept_invitation(
        iid: str, request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)
    ):
        i = db.get(WorkspaceInvitation, iid)
        if not i or not user.onboarded or not user.email or i.email != user.email.lower():
            deny(db, request, user, "invitation.accept")
        # Same parent lock as all membership writes: acceptance, revocation and role changes serialize.
        w = db.scalar(select(Workspace).where(Workspace.id == i.workspace_id).with_for_update())
        db.refresh(i)
        inviter = db.get(User, i.invited_by)
        authority = member_for(db, i.invited_by, i.workspace_id)
        authorized = (
            inviter
            and inviter.active
            and (
                is_platform_admin(db, inviter)
                or (authority and authority.status == "active" and authority.role == "Workspace admin")
            )
        )
        if not authorized or not invitation_active(i):
            raise HTTPException(409, "Invitation expired, revoked, already accepted or no longer authorized")
        if member_for(db, user.id, i.workspace_id):
            raise HTTPException(409, "Membership already exists; ask an admin to review your access")
        db.add(Membership(user_id=user.id, workspace_id=i.workspace_id, role=i.role, status="active"))
        i.status = "accepted"
        audit(
            db,
            request,
            "invitation.accept",
            "success",
            user.id,
            i.workspace_id,
            {"invitation_id": i.id, "role": i.role},
            workspace_id=i.workspace_id,
        )
        db.commit()
        return {"workspaceId": w.id}

    return router
