"""Configuration-first registry. Registration never invokes endpoints or grants execution access."""

from datetime import timezone
import hashlib
import ipaddress
import json
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DBSession

from .database import get_db
from .knowledge_access import validate_attachments
from .config import settings
from .models import Agent, AgentVersion, Membership, ModelConnection, User, Workspace, now


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class KnowledgeBinding(StrictModel):
    source_id: UUID
    grant_revision: int = Field(ge=1, strict=True)


class NativeConfiguration(StrictModel):
    knowledge_sources: list[KnowledgeBinding] = Field(default_factory=list, max_length=3)

    @field_validator("knowledge_sources")
    @classmethod
    def distinct_sources(cls, value):
        if len({item.source_id for item in value}) != len(value):
            raise ValueError("Attach each source once")
        return value

    instructions: str = Field(min_length=1, max_length=20000)
    model_reference: str = Field(default="", max_length=128)
    model_connection_id: UUID | None = None
    model_connection_revision: int | None = Field(default=None, ge=1)
    temperature: float = Field(default=0.2, ge=0, le=2, allow_inf_nan=False)
    max_output_tokens: int = Field(default=2048, ge=1, le=32000, strict=True)


class ExternalConfiguration(StrictModel):
    framework: str = Field(default="", max_length=100)
    platform: str = Field(default="", max_length=100)
    endpoint: str = Field(default="", max_length=1000)
    declared_capabilities: list[Literal["traces", "usage", "evaluation", "invocation"]] = Field(
        default_factory=list, max_length=4
    )

    @field_validator("endpoint")
    @classmethod
    def endpoint_metadata_only(cls, value):
        if not value:
            return value
        try:
            url = urlsplit(value)
            if (
                url.scheme != "https"
                or not url.hostname
                or url.username is not None
                or url.password is not None
                or url.query
                or url.fragment
                or any(c.isspace() for c in value)
                or url.hostname.lower() in {"localhost", "localhost.localdomain"}
                or url.hostname.lower().endswith(".localhost")
            ):
                raise ValueError()
            _ = url.port
            try:
                address = ipaddress.ip_address(url.hostname)
            except ValueError:
                address = None
            if address and not address.is_global:
                raise ValueError()
        except ValueError:
            raise ValueError(
                "Use an HTTPS endpoint without credentials, query parameters or local IP addresses"
            )
        return value


class AgentFields(StrictModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=1000)
    kind: Literal["native", "external"]
    owner_id: UUID | None = None
    risk: Literal["low", "medium", "high"] = "low"
    tags: list[str] = Field(default_factory=list, max_length=10)
    native: NativeConfiguration | None = None
    external: ExternalConfiguration | None = None

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, value):
        tags = list(dict.fromkeys(t.strip().lower() for t in value))
        if any(not t or len(t) > 40 for t in tags):
            raise ValueError("Tags must contain 1–40 characters")
        return tags

    @model_validator(mode="after")
    def configuration_matches_kind(self):
        if (self.kind == "native" and (self.native is None or self.external is not None)) or (
            self.kind == "external" and (self.external is None or self.native is not None)
        ):
            raise ValueError("Provide only the configuration for the selected agent type")
        if self.native and not self.native.model_reference and not self.native.model_connection_id:
            raise ValueError("Select a model connection or provide a legacy model reference")
        return self


class CreateAgent(AgentFields):
    request_id: UUID


class UpdateAgent(AgentFields):
    expected_revision: int = Field(ge=1, strict=True)
    lifecycle: Literal["draft", "registered", "archived"]


class CreateVersion(StrictModel):
    expected_revision: int = Field(ge=1, strict=True)
    request_id: UUID
    note: str = Field(default="", max_length=500)


def timestamp(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def snapshot(a):
    return {
        "name": a.name,
        "description": a.description,
        "kind": a.kind,
        "ownerId": a.owner_id,
        "risk": a.risk,
        "tags": a.tags,
        "configuration": a.configuration,
    }


def agent_router(authenticated, audit):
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
            or (write and m.role not in {"Workspace admin", "Agent developer"})
        ):
            audit(
                db,
                request,
                "agent.write" if write else "agent.read",
                "denied",
                user.id,
                "agent_registry",
                workspace_id=wid,
            )
            db.commit()
            raise HTTPException(403, "Agent registry access denied")
        return m

    def find(db, wid, aid):
        a = db.scalar(
            select(Agent)
            .where(Agent.id == str(aid), Agent.workspace_id == wid)
            .execution_options(populate_existing=True)
        )
        if not a:
            raise HTTPException(404, "Agent not found")
        return a

    def serialize(db, a, edit):
        owner = db.get(User, a.owner_id)
        latest = (
            db.scalar(
                select(AgentVersion).where(
                    AgentVersion.agent_id == a.id, AgentVersion.number == a.latest_version
                )
            )
            if a.latest_version
            else None
        )
        connection = (
            db.get(ModelConnection, a.configuration.get("model_connection_id"))
            if a.kind == "native" and a.configuration.get("model_connection_id")
            else None
        )
        credential = (
            settings().model_credential_bindings.get(a.workspace_id, {}).get(connection.credential_reference)
            if connection
            else None
        )
        executable = bool(
            edit
            and settings().playground_enabled
            and a.lifecycle == "draft"
            and connection
            and connection.enabled
            and connection.workspace_id == a.workspace_id
            and connection.revision == a.configuration.get("model_connection_revision")
            and credential
            and credential.get_secret_value().strip()
        )
        return {
            "id": a.id,
            "workspaceId": a.workspace_id,
            **snapshot(a),
            "ownerName": owner.name if owner else "Former user",
            "lifecycle": a.lifecycle,
            "revision": a.revision,
            "latestVersion": a.latest_version or None,
            "createdAt": timestamp(a.created_at),
            "updatedAt": timestamp(a.updated_at),
            "canEdit": edit,
            "hasUnversionedChanges": latest is None or latest.snapshot != snapshot(a),
            "coverage": "not_connected" if a.kind == "external" else "configuration_only",
            "executionEnabled": executable,
            "telemetryVerified": False,
            "policyEnforcement": "not_enforced",
        }

    def version_json(v):
        return {
            "id": v.id,
            "agentId": v.agent_id,
            "number": v.number,
            "schemaVersion": v.schema_version,
            "snapshot": v.snapshot,
            "note": v.note,
            "createdBy": v.created_by,
            "createdAt": timestamp(v.created_at),
            "status": "snapshot",
            "validation": "configuration_schema_valid",
        }

    def apply(db, body, user, membership, wid, request, existing=None):
        owner = str(body.owner_id) if body.owner_id else existing.owner_id if existing else user.id
        if membership.role != "Workspace admin" and owner != (existing.owner_id if existing else user.id):
            audit(
                db,
                request,
                "agent.owner_change",
                "denied",
                user.id,
                existing.id if existing else "agent_registry",
                workspace_id=wid,
            )
            db.commit()
            raise HTTPException(403, "Only a workspace admin can assign a different owner")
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
            raise HTTPException(422, "Choose an active member of this workspace as owner")
        collision = db.scalar(
            select(Agent).where(
                Agent.workspace_id == wid,
                Agent.normalized_name == body.name.casefold(),
                Agent.id != (existing.id if existing else ""),
            )
        )
        if collision:
            raise HTTPException(409, "An agent with this name already exists in this workspace")
        config = (body.native if body.kind == "native" else body.external).model_dump(mode="json")
        if body.native and body.native.model_connection_id:
            connection = db.scalar(
                select(ModelConnection).where(
                    ModelConnection.id == str(body.native.model_connection_id),
                    ModelConnection.workspace_id == wid,
                )
            )
            current_id = existing.configuration.get("model_connection_id") if existing else None
            if not connection or (not connection.enabled and current_id != connection.id):
                raise HTTPException(422, "Select an enabled model connection in this workspace")
            config["model_reference"] = connection.deployment
            config["model_connection_revision"] = connection.revision
        elif body.native:
            config.pop("model_connection_id", None)
            config.pop("model_connection_revision", None)
        if body.native and (
            not existing
            or config.get("knowledge_sources", []) != existing.configuration.get("knowledge_sources", [])
        ):
            validate_attachments(
                db, wid, user.id, existing.id if existing else None, config.get("knowledge_sources", [])
            )
        values = {
            "name": body.name,
            "normalized_name": body.name.casefold(),
            "description": body.description,
            "owner_id": owner,
            "risk": body.risk,
            "tags": body.tags,
            "configuration": config,
        }
        if existing:
            for k, v in values.items():
                setattr(existing, k, v)
        return values

    @router.get("/api/workspaces/{wid}/agents")
    def list_agents(
        wid: str,
        request: Request,
        search: str = Query("", max_length=100),
        kind: Literal["native", "external"] | None = None,
        lifecycle: Literal["draft", "registered", "archived"] | None = None,
        risk: Literal["low", "medium", "high"] | None = None,
        owner_id: UUID | None = None,
        offset: int = Query(0, ge=0, le=1000000),
        limit: int = Query(25, ge=1, le=100),
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        m = authorize(db, request, user, wid)
        conditions = [Agent.workspace_id == wid]
        if search.strip():
            conditions.append(func.lower(Agent.name).contains(search.strip().lower(), autoescape=True))
        for column, value in [
            (Agent.kind, kind),
            (Agent.lifecycle, lifecycle),
            (Agent.risk, risk),
            (Agent.owner_id, str(owner_id) if owner_id else None),
        ]:
            if value:
                conditions.append(column == value)
        edit = m.role in {"Workspace admin", "Agent developer"}
        total = db.scalar(select(func.count()).select_from(Agent).where(*conditions))
        rows = db.scalars(
            select(Agent)
            .where(*conditions)
            .order_by(Agent.updated_at.desc(), Agent.id)
            .offset(offset)
            .limit(limit)
        )
        result = {"agents": [serialize(db, a, edit) for a in rows], "total": total, "canCreate": edit}
        db.commit()
        return result

    @router.get("/api/workspaces/{wid}/agent-owners")
    def owners(wid: str, request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)):
        m = authorize(db, request, user, wid)
        query = (
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(
                Membership.workspace_id == wid,
                Membership.status == "active",
                User.active.is_(True),
                User.onboarded.is_(True),
            )
        )
        if m.role != "Workspace admin":
            query = query.where(User.id == user.id)
        result = {
            "owners": [{"id": u.id, "name": u.name} for u in db.scalars(query.order_by(User.name, User.id))]
        }
        db.commit()
        return result

    @router.post("/api/workspaces/{wid}/agents", status_code=201)
    def create(
        wid: str,
        body: CreateAgent,
        request: Request,
        response: Response,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        m = authorize(db, request, user, wid, True)
        key = str(body.request_id)
        mark = fingerprint(body.model_dump(mode="json", exclude={"request_id"}))
        previous = db.scalar(select(Agent).where(Agent.workspace_id == wid, Agent.request_key == key))
        if previous:
            if previous.created_by != user.id or previous.creation_fingerprint != mark:
                raise HTTPException(409, "Creation request has already been used")
            response.status_code = 200
            result = serialize(db, previous, True)
            db.commit()
            return result
        values = apply(db, body, user, m, wid, request)
        a = Agent(
            workspace_id=wid,
            kind=body.kind,
            created_by=user.id,
            lifecycle="draft" if body.kind == "native" else "registered",
            request_key=key,
            creation_fingerprint=mark,
            **values,
        )
        db.add(a)
        db.flush()
        audit(
            db,
            request,
            "agent.create",
            "success",
            user.id,
            a.id,
            {"agent_id": a.id, "kind": a.kind},
            workspace_id=wid,
        )
        result = serialize(db, a, True)
        db.commit()
        return result

    @router.get("/api/workspaces/{wid}/agents/{aid}")
    def detail(
        wid: str, aid: UUID, request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)
    ):
        m = authorize(db, request, user, wid)
        result = serialize(db, find(db, wid, aid), m.role in {"Workspace admin", "Agent developer"})
        db.commit()
        return result

    @router.patch("/api/workspaces/{wid}/agents/{aid}")
    def update(
        wid: str,
        aid: UUID,
        body: UpdateAgent,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        m = authorize(db, request, user, wid, True)
        a = find(db, wid, aid)
        if body.expected_revision != a.revision:
            raise HTTPException(409, "This agent changed. Reload the latest configuration before saving.")
        if body.kind != a.kind:
            raise HTTPException(422, "Agent type cannot be changed")
        if body.lifecycle not in (
            {"draft", "archived"} if a.kind == "native" else {"registered", "archived"}
        ):
            raise HTTPException(422, "Invalid lifecycle for this agent type")
        apply(db, body, user, m, wid, request, a)
        a.lifecycle = body.lifecycle
        a.revision += 1
        a.updated_at = now()
        audit(
            db,
            request,
            "agent.update",
            "success",
            user.id,
            a.id,
            {"agent_id": a.id, "revision": a.revision},
            workspace_id=wid,
        )
        result = serialize(db, a, True)
        db.commit()
        return result

    @router.get("/api/workspaces/{wid}/agents/{aid}/versions")
    def versions(
        wid: str,
        aid: UUID,
        request: Request,
        before: int | None = Query(None, ge=1),
        limit: int = Query(50, ge=1, le=100),
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        authorize(db, request, user, wid)
        a = find(db, wid, aid)
        conditions = [AgentVersion.agent_id == a.id]
        if before is not None:
            conditions.append(AgentVersion.number < before)
        rows = list(
            db.scalars(
                select(AgentVersion).where(*conditions).order_by(AgentVersion.number.desc()).limit(limit + 1)
            )
        )
        summaries = []
        for v in rows[:limit]:
            item = version_json(v)
            item.pop("snapshot")
            summaries.append(item)
        result = {
            "versions": summaries,
            "total": a.latest_version,
            "nextBefore": rows[limit - 1].number if len(rows) > limit else None,
        }
        db.commit()
        return result

    @router.post("/api/workspaces/{wid}/agents/{aid}/versions", status_code=201)
    def create_version(
        wid: str,
        aid: UUID,
        body: CreateVersion,
        request: Request,
        response: Response,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        authorize(db, request, user, wid, True)
        a = find(db, wid, aid)
        key = str(body.request_id)
        mark = fingerprint(body.model_dump(mode="json", exclude={"request_id"}))
        prior = db.scalar(
            select(AgentVersion).where(AgentVersion.agent_id == a.id, AgentVersion.request_key == key)
        )
        if prior:
            if prior.created_by != user.id or prior.request_fingerprint != mark:
                raise HTTPException(409, "Version request has already been used")
            response.status_code = 200
            result = {"version": version_json(prior), "agent": serialize(db, a, True)}
            db.commit()
            return result
        if a.revision != body.expected_revision:
            raise HTTPException(409, "This agent changed. Reload before creating a version.")
        if a.lifecycle == "archived":
            raise HTTPException(409, "Restore the agent before creating another version")
        latest = (
            db.scalar(
                select(AgentVersion).where(
                    AgentVersion.agent_id == a.id, AgentVersion.number == a.latest_version
                )
            )
            if a.latest_version
            else None
        )
        if latest and latest.snapshot == snapshot(a):
            raise HTTPException(409, "No saved changes since the latest version")
        validate_attachments(db, wid, user.id, a.id, a.configuration.get("knowledge_sources", []))
        a.latest_version += 1
        a.revision += 1
        a.updated_at = now()
        v = AgentVersion(
            agent_id=a.id,
            number=a.latest_version,
            snapshot=snapshot(a),
            schema_version=2 if a.configuration.get("knowledge_sources") else 1,
            note=body.note,
            created_by=user.id,
            request_key=key,
            request_fingerprint=mark,
        )
        db.add(v)
        db.flush()
        audit(
            db,
            request,
            "agent.version_created",
            "success",
            user.id,
            a.id,
            {"agent_id": a.id, "version": v.number},
            workspace_id=wid,
        )
        result = {"version": version_json(v), "agent": serialize(db, a, True)}
        db.commit()
        return result

    @router.get("/api/workspaces/{wid}/agents/{aid}/versions/{vid}")
    def version_detail(
        wid: str,
        aid: UUID,
        vid: UUID,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        authorize(db, request, user, wid)
        a = find(db, wid, aid)
        v = db.scalar(select(AgentVersion).where(AgentVersion.id == str(vid), AgentVersion.agent_id == a.id))
        if not v:
            raise HTTPException(404, "Version not found")
        result = version_json(v)
        db.commit()
        return result

    return router
