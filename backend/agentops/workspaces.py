"""Workspace administration, scoped membership and action-level permissions."""

import hashlib
import json
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DBSession

from .database import get_db
from .models import Identity, Membership, PlatformAdmin, User, Workspace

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
    administrator_id: UUID
    request_id: UUID


class AddMember(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: UUID
    role: Role = "Viewer"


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
    }


def workspace_router(authenticated, audit):
    router = APIRouter()

    def deny(db, request, user, action, status=403, message="Workspace access denied"):
        audit(db, request, action, "denied", user.id, "workspace_administration")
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
            deny(db, request, user, action)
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

    @router.get("/api/me/permissions")
    def permissions(request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)):
        admin = user.onboarded and is_platform_admin(db, user)
        memberships = list(
            db.scalars(select(Membership).where(Membership.user_id == user.id, Membership.status == "active"))
        )
        db.commit()
        return {
            "platformAdmin": admin,
            "canCreateWorkspace": admin,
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
        platform_required(db, request, user, "workspace.create")
        key = str(body.request_id)
        fingerprint = hashlib.sha256(
            json.dumps(
                {
                    "name": body.name,
                    "description": body.description,
                    "administrator": str(body.administrator_id),
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()

        def replay(existing):
            if existing.created_by != user.id or existing.creation_fingerprint != fingerprint:
                deny(db, request, user, "workspace.create", 409, "Creation request has already been used")
            response.status_code = 200
            result = workspace_json(existing, member_for(db, user.id, existing.id), True)
            db.commit()
            return result

        existing = db.scalar(select(Workspace).where(Workspace.creation_key == key))
        if existing:
            return replay(existing)
        target = ready_user(db, str(body.administrator_id))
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
            )
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = db.scalar(select(Workspace).where(Workspace.creation_key == key))
            if existing:
                return replay(existing)
            raise HTTPException(409, "Workspace could not be created; retry the request")
        return workspace_json(workspace, member_for(db, user.id, workspace.id), True)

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
        audit(db, request, "membership.lookup", "success", user.id, wid)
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
                audit(db, request, "membership.change", "last_admin_protected", user.id, wid)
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
        )
        db.commit()
        return member_json(member, target)

    return router
