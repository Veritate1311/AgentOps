"""Azure connection metadata. No inference, probes or secret values in responses."""

import re
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from pydantic import Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .agents import StrictModel, fingerprint, timestamp
from .config import settings
from .database import get_db
from .models import Membership, ModelConnection, Workspace, now


WorkspaceId = Annotated[
    str, Path(pattern=r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
]


def credential_labels(wid):
    return sorted(
        k
        for k, v in settings().model_credential_bindings.get(wid, {}).items()
        if re.fullmatch(r"[A-Za-z0-9_-]{1,80}", k) and v.get_secret_value().strip()
    )


class ModelFields(StrictModel):
    name: str = Field(min_length=1, max_length=100)
    provider: Literal["azure_openai"] = "azure_openai"
    endpoint: str = Field(max_length=255)
    deployment: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,128}$")
    model_label: str = Field(default="", max_length=100)
    credential_reference: str = Field(default="", pattern=r"^[A-Za-z0-9_-]{0,80}$")
    enabled: bool = Field(default=True, strict=True)

    @field_validator("endpoint")
    @classmethod
    def azure_origin(cls, value):
        match = re.fullmatch(
            r"https://([a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.openai\.azure\.com)(?:/|/openai/v1/?)?",
            value,
        )
        if not match:
            raise ValueError(
                "Use a public Azure OpenAI resource HTTPS endpoint without credentials, ports or query parameters"
            )
        return "https://" + match[1].lower()


class CreateModel(ModelFields):
    request_id: UUID


class UpdateModel(ModelFields):
    expected_revision: int = Field(ge=1, strict=True)


def model_router(authenticated, audit):
    router = APIRouter()

    def authorize(db, request, user, wid, write=False):
        w = db.scalar(
            select(Workspace).where(Workspace.id == wid).with_for_update()
            if write
            else select(Workspace).where(Workspace.id == wid)
        )
        m = db.scalar(
            select(Membership)
            .where(Membership.workspace_id == wid, Membership.user_id == user.id)
            .execution_options(populate_existing=True)
        )
        if (
            not w
            or not user.onboarded
            or not m
            or m.status != "active"
            or (write and m.role != "Workspace admin")
        ):
            audit(
                db,
                request,
                "model.write" if write else "model.read",
                "denied",
                user.id,
                "model_catalog",
                workspace_id=wid,
            )
            db.commit()
            raise HTTPException(403, "Model catalog access denied")
        return m

    def dto(a, manage):
        available = a.credential_reference in credential_labels(a.workspace_id)
        return {
            "id": a.id,
            "workspaceId": a.workspace_id,
            "name": a.name,
            "provider": "azure_openai",
            "endpoint": a.endpoint,
            "apiBaseUrl": a.endpoint + "/openai/v1/",
            "deployment": a.deployment,
            "modelLabel": a.model_label,
            "credentialReference": a.credential_reference,
            "credentialState": "configured"
            if available
            else "missing"
            if a.credential_reference
            else "not_assigned",
            "enabled": a.enabled,
            "revision": a.revision,
            "canManage": manage,
            "verification": "not_verified",
            "executionEnabled": False,
            "createdAt": timestamp(a.created_at),
            "updatedAt": timestamp(a.updated_at),
        }

    def find(db, wid, mid):
        a = db.scalar(
            select(ModelConnection)
            .where(ModelConnection.id == str(mid), ModelConnection.workspace_id == wid)
            .execution_options(populate_existing=True)
        )
        if not a:
            raise HTTPException(404, "Model connection not found")
        return a

    def values(db, wid, body, existing=None):
        previous = existing.credential_reference if existing else ""
        if (
            body.credential_reference
            and body.credential_reference != previous
            and body.credential_reference not in credential_labels(wid)
        ):
            raise HTTPException(
                422,
                "Choose a credential reference configured for this workspace, or save without credentials",
            )
        duplicate = db.scalar(
            select(ModelConnection).where(
                ModelConnection.workspace_id == wid,
                ModelConnection.normalized_name == body.name.casefold(),
                ModelConnection.id != (existing.id if existing else ""),
            )
        )
        if duplicate:
            raise HTTPException(409, "A model connection with this name already exists")
        return {
            "name": body.name,
            "normalized_name": body.name.casefold(),
            "endpoint": body.endpoint,
            "deployment": body.deployment,
            "model_label": body.model_label,
            "credential_reference": body.credential_reference,
            "enabled": body.enabled,
        }

    @router.get("/api/workspaces/{wid}/model-credential-references")
    def references(
        wid: WorkspaceId, request: Request, user=Depends(authenticated), db: Session = Depends(get_db)
    ):
        authorize(db, request, user, wid, True)
        result = {"references": credential_labels(wid)}
        db.commit()
        return result

    @router.get("/api/workspaces/{wid}/models")
    def catalog(
        wid: WorkspaceId,
        request: Request,
        search: str = Query("", max_length=100),
        limit: int = Query(25, ge=1, le=100),
        offset: int = Query(0, ge=0, le=1000000),
        user=Depends(authenticated),
        db: Session = Depends(get_db),
    ):
        m = authorize(db, request, user, wid)
        filters = [ModelConnection.workspace_id == wid]
        if search.strip():
            filters.append(func.lower(ModelConnection.name).contains(search.strip().lower(), autoescape=True))
        rows = db.scalars(
            select(ModelConnection)
            .where(*filters)
            .order_by(ModelConnection.updated_at.desc(), ModelConnection.id)
            .limit(limit)
            .offset(offset)
        )
        manage = m.role == "Workspace admin"
        result = {
            "models": [dto(a, manage) for a in rows],
            "total": db.scalar(select(func.count()).select_from(ModelConnection).where(*filters)),
            "canManage": manage,
        }
        db.commit()
        return result

    @router.post("/api/workspaces/{wid}/models", status_code=201)
    def create(
        wid: WorkspaceId,
        body: CreateModel,
        request: Request,
        response: Response,
        user=Depends(authenticated),
        db: Session = Depends(get_db),
    ):
        authorize(db, request, user, wid, True)
        mark = fingerprint(body.model_dump(mode="json", exclude={"request_id"}))
        previous = db.scalar(
            select(ModelConnection).where(
                ModelConnection.workspace_id == wid, ModelConnection.request_key == str(body.request_id)
            )
        )
        if previous:
            if previous.created_by != user.id or previous.creation_fingerprint != mark:
                raise HTTPException(409, "Creation request already used")
            response.status_code = 200
            result = dto(previous, True)
            db.commit()
            return result
        a = ModelConnection(
            workspace_id=wid,
            created_by=user.id,
            request_key=str(body.request_id),
            creation_fingerprint=mark,
            **values(db, wid, body),
        )
        db.add(a)
        db.flush()
        audit(db, request, "model.create", "success", user.id, a.id, {"model_id": a.id}, workspace_id=wid)
        result = dto(a, True)
        db.commit()
        return result

    @router.get("/api/workspaces/{wid}/models/{mid}")
    def detail(
        wid: WorkspaceId,
        mid: UUID,
        request: Request,
        user=Depends(authenticated),
        db: Session = Depends(get_db),
    ):
        m = authorize(db, request, user, wid)
        result = dto(find(db, wid, mid), m.role == "Workspace admin")
        db.commit()
        return result

    @router.patch("/api/workspaces/{wid}/models/{mid}")
    def update(
        wid: WorkspaceId,
        mid: UUID,
        body: UpdateModel,
        request: Request,
        user=Depends(authenticated),
        db: Session = Depends(get_db),
    ):
        authorize(db, request, user, wid, True)
        a = find(db, wid, mid)
        if a.revision != body.expected_revision:
            raise HTTPException(409, "This connection changed. Reload it before saving.")
        for k, v in values(db, wid, body, a).items():
            setattr(a, k, v)
        a.revision += 1
        a.updated_at = now()
        audit(
            db,
            request,
            "model.update",
            "success",
            user.id,
            a.id,
            {"model_id": a.id, "revision": a.revision},
            workspace_id=wid,
        )
        result = dto(a, True)
        db.commit()
        return result

    return router
