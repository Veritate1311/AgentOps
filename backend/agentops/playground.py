"""Private native Playground sessions; bounded, revocable, persisted execution."""

import asyncio
import json
import logging
from datetime import timedelta
from time import monotonic
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from fastapi.encoders import jsonable_encoder
from pydantic import Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session as DBSession, sessionmaker
from sqlalchemy.exc import DBAPIError

from . import native_runtime
from .agents import StrictModel, fingerprint, snapshot, timestamp
from .config import settings
from .database import get_db
from .model_connections import WorkspaceId, credential_labels
from .knowledge_access import (
    KnowledgeFailure,
    evidence_json,
    pin_corpus,
    require_session_knowledge,
    retrieve_context,
    session_allowed,
    session_visibility,
)
from .models import (
    Agent,
    AgentVersion,
    AuditEvent,
    Membership,
    ModelConnection,
    PlaygroundRun,
    PlaygroundSession,
    Session,
    User,
    Workspace,
    now,
)


class CreateSession(StrictModel):
    agent_id: UUID
    version_id: UUID | None = None
    title: str = Field(default="", max_length=120)
    request_id: UUID


class CreateRun(StrictModel):
    prompt: str = Field(min_length=1, max_length=8000)
    request_id: UUID


def recover(db, wid):
    db.execute(
        update(PlaygroundRun)
        .where(
            PlaygroundRun.workspace_id == wid,
            PlaygroundRun.status == "running",
            PlaygroundRun.heartbeat_at < now() - timedelta(seconds=90),
        )
        .values(status="interrupted", error_code="worker_interrupted", finished_at=now())
    )


def run_json(run, db=None):
    return {
        "id": run.id,
        "citations": evidence_json(db, run),
        "sessionId": run.session_id,
        "sequence": run.sequence,
        "prompt": run.prompt,
        "output": run.output,
        "status": run.status,
        "errorCode": run.error_code,
        "usage": run.usage,
        "durationMs": run.duration_ms,
        "cancelRequested": run.cancel_requested,
        "startedAt": timestamp(run.started_at),
        "finishedAt": timestamp(run.finished_at) if run.finished_at else None,
    }


def session_json(s):
    return {
        "id": s.id,
        "agentId": s.agent_id,
        "title": s.title,
        "configuration": s.configuration,
        "createdAt": timestamp(s.created_at),
    }


def execution_check(db, wid, uid, sid, model_id, revision):
    cfg = settings()
    if not cfg.playground_enabled:
        return "execution_disabled"
    user = db.get(User, uid)
    auth = db.get(Session, sid)
    m = db.scalar(select(Membership).where(Membership.workspace_id == wid, Membership.user_id == uid))
    if (
        not user
        or not user.active
        or not user.onboarded
        or not auth
        or timestamp(auth.expires_at) <= now()
        or timestamp(auth.last_seen_at) + timedelta(minutes=30) <= now()
        or not m
        or m.status != "active"
        or m.role not in {"Workspace admin", "Agent developer"}
    ):
        return "access_lost"
    model = db.get(ModelConnection, model_id)
    if not model or not model.enabled or model.revision != revision:
        return "connection_changed"
    if model.credential_reference not in credential_labels(wid):
        return "credentials_missing"
    return ""


async def execute(factory, run_id, auth_id):
    started = monotonic()
    iterator = None
    pending = None
    output = ""
    usage = {}
    error = ""
    status = "failed"
    has_knowledge = False
    try:
        with factory() as db:
            run = db.get(PlaygroundRun, run_id)
            db.scalar(select(Workspace).where(Workspace.id == run.workspace_id).with_for_update())
            s = db.get(PlaygroundSession, run.session_id)
            has_knowledge = bool(s.knowledge_count)
            connection = s.configuration["connection"]
            config = s.configuration["agent"]["configuration"]
            history = list(
                db.scalars(
                    select(PlaygroundRun)
                    .where(
                        PlaygroundRun.session_id == s.id,
                        PlaygroundRun.status == "completed",
                        PlaygroundRun.sequence < run.sequence,
                    )
                    .order_by(PlaygroundRun.sequence)
                )
            )
            messages = [{"role": "system", "content": config["instructions"]}]
            for old in history:
                messages.extend(
                    [{"role": "user", "content": old.prompt}, {"role": "assistant", "content": old.output}]
                )
            messages.append({"role": "user", "content": run.prompt})
            wid, uid, mid = run.workspace_id, run.user_id, s.model_id
            reason = execution_check(db, wid, uid, auth_id, mid, connection["revision"])
            if reason:
                raise native_runtime.RuntimeFailure(reason)
            messages = retrieve_context(db, s, run, messages)
            db.commit()
        iterator = native_runtime.graph_stream(connection, messages, config)
        async with asyncio.timeout(settings().playground_timeout_seconds):
            while True:
                with factory() as db:
                    db.scalar(select(Workspace).where(Workspace.id == wid).with_for_update())
                    run = db.get(PlaygroundRun, run_id)
                    if not run or run.status != "running":
                        raise native_runtime.RuntimeFailure("worker_interrupted")
                    if run.cancel_requested:
                        raise native_runtime.RuntimeFailure("cancelled")
                    reason = execution_check(db, wid, uid, auth_id, mid, connection["revision"])
                    if reason:
                        raise native_runtime.RuntimeFailure(reason)
                    agent = db.get(Agent, s.agent_id)
                    if not agent or agent.lifecycle == "archived":
                        raise native_runtime.RuntimeFailure("agent_archived")
                    if not session_allowed(db, db.get(PlaygroundSession, run.session_id)):
                        raise native_runtime.RuntimeFailure("knowledge_access_lost")
                    run.heartbeat_at = now()
                    db.commit()
                if pending is None:
                    pending = asyncio.create_task(anext(iterator))
                done, _ = await asyncio.wait({pending}, timeout=0.25)
                if not done:
                    continue
                try:
                    event = pending.result()
                except StopAsyncIteration:
                    break
                pending = None
                if "delta" in event:
                    output += event["delta"]
                    if len(output) > 32000:
                        output = output[:32000]
                        raise native_runtime.RuntimeFailure("output_limit")
                if "usage" in event:
                    usage = event["usage"]
                if event.get("truncated"):
                    usage = {**usage, "truncated": True}
                with factory() as db:
                    db.scalar(select(Workspace).where(Workspace.id == wid).with_for_update())
                    run = db.get(PlaygroundRun, run_id)
                    if run and not session_allowed(db, db.get(PlaygroundSession, run.session_id)):
                        raise native_runtime.RuntimeFailure("knowledge_access_lost")
                    if run and run.status == "running":
                        run.output = output
                        run.usage = usage
                        run.heartbeat_at = now()
                        db.commit()
        if not output.strip():
            raise native_runtime.RuntimeFailure("empty_response")
        status = "completed"
    except (native_runtime.RuntimeFailure, KnowledgeFailure) as exc:
        error = exc.code
        status = (
            "cancelled"
            if error == "cancelled"
            else "interrupted"
            if error == "worker_interrupted"
            else "failed"
        )
    except DBAPIError:
        error = "knowledge_search_unavailable" if has_knowledge else "provider_error"
    except TimeoutError:
        error = "timeout"
    except asyncio.CancelledError:
        status = "interrupted"
        error = "worker_interrupted"
    except Exception:
        # Provider exception text can contain endpoint details/headers. Never expose or audit it.
        error = "provider_error"
    finally:
        if pending:
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
        if iterator:
            try:
                await iterator.aclose()
            except Exception:
                pass
        with factory() as db:
            run = db.get(PlaygroundRun, run_id)
            if run and run.status == "running":
                if run.cancel_requested:
                    status = "cancelled"
                    error = "cancelled"
                run.output = output
                run.usage = usage
                run.status = status
                run.error_code = error
                run.duration_ms = int((monotonic() - started) * 1000)
                run.finished_at = now()
                run.heartbeat_at = now()
                db.add(
                    AuditEvent(
                        workspace_id=run.workspace_id,
                        actor_id=run.user_id,
                        action="playground.run_finished",
                        resource=run.id,
                        result="success" if status == "completed" else status,
                        correlation_id=run.id,
                        details={"run_id": run.id, "status": status, "error_code": error},
                    )
                )
                db.commit()


def playground_router(authenticated, audit):
    from contextlib import asynccontextmanager

    tasks = set()

    def finished(task):
        tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            # Retrieve failures without logging DB parameters or conversation content.
            logging.getLogger(__name__).error(
                "Playground worker stopped; scoped stale-run recovery is required."
            )

    @asynccontextmanager
    async def lifespan(app):
        yield
        for task in list(tasks):
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    router = APIRouter(lifespan=lifespan)

    def authorize(db, request, user, wid, write=False):
        w = db.scalar(select(Workspace).where(Workspace.id == wid).with_for_update())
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
            audit(db, request, "playground.access", "denied", user.id, "playground", workspace_id=wid)
            db.commit()
            raise HTTPException(403, "Playground access denied")
        recover(db, wid)
        return m

    def owned(db, request, wid, uid, sid):
        s = db.scalar(
            select(PlaygroundSession).where(
                PlaygroundSession.id == str(sid),
                PlaygroundSession.workspace_id == wid,
                PlaygroundSession.user_id == uid,
            )
        )
        if not s:
            raise HTTPException(404, "Playground session not found")
        require_session_knowledge(db, s, request)
        return s

    @router.get("/api/workspaces/{wid}/playground")
    def options(
        wid: WorkspaceId, request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)
    ):
        m = authorize(db, request, user, wid)
        sessions = list(
            db.scalars(
                select(PlaygroundSession)
                .where(
                    PlaygroundSession.workspace_id == wid,
                    PlaygroundSession.user_id == user.id,
                    session_visibility(),
                )
                .order_by(PlaygroundSession.created_at.desc())
                .limit(50)
            )
        )
        result = {
            "sessions": [session_json(s) for s in sessions],
            "canExecute": m.role in {"Workspace admin", "Agent developer"},
            "executionEnabled": settings().playground_enabled,
            "limits": {
                "maxOutputTokens": settings().playground_max_output_tokens,
                "timeoutSeconds": settings().playground_timeout_seconds,
                "maxPromptCharacters": 8000,
                "maxTurns": 12,
            },
        }
        db.commit()
        return result

    @router.post("/api/workspaces/{wid}/playground/sessions", status_code=201)
    def create_session(
        wid: WorkspaceId,
        body: CreateSession,
        request: Request,
        response: Response,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        authorize(db, request, user, wid, True)
        mark = fingerprint(body.model_dump(mode="json", exclude={"request_id"}))
        old = db.scalar(
            select(PlaygroundSession).where(
                PlaygroundSession.workspace_id == wid,
                PlaygroundSession.user_id == user.id,
                PlaygroundSession.request_key == str(body.request_id),
            )
        )
        if old:
            if old.creation_fingerprint != mark:
                raise HTTPException(409, "Session request already used")
            require_session_knowledge(db, old, request)
            response.status_code = 200
            result = session_json(old)
            db.commit()
            return result
        a = db.scalar(select(Agent).where(Agent.id == str(body.agent_id), Agent.workspace_id == wid))
        if not a or a.kind != "native" or a.lifecycle == "archived":
            raise HTTPException(422, "Select an active native agent")
        config = snapshot(a)
        version = None
        if body.version_id:
            v = db.scalar(
                select(AgentVersion).where(
                    AgentVersion.id == str(body.version_id), AgentVersion.agent_id == a.id
                )
            )
            if not v:
                raise HTTPException(404, "Agent version not found")
            config = v.snapshot
            version = v.number
        native = config["configuration"]
        model = db.scalar(
            select(ModelConnection).where(
                ModelConnection.id == native.get("model_connection_id"), ModelConnection.workspace_id == wid
            )
        )
        if not model or not model.enabled:
            raise HTTPException(422, "Select a workspace model connection in the agent configuration first")
        if model.revision != native.get("model_connection_revision"):
            raise HTTPException(
                409,
                "The model connection changed. Save the agent with the current connection before creating a session; historical versions cannot be silently upgraded.",
            )
        frozen = {
            "agent": config,
            "agentRevision": a.revision,
            "version": version,
            "connection": {
                "id": model.id,
                "workspaceId": wid,
                "revision": model.revision,
                "endpoint": model.endpoint,
                "deployment": model.deployment,
                "credentialReference": model.credential_reference,
            },
        }
        s = PlaygroundSession(
            workspace_id=wid,
            user_id=user.id,
            agent_id=a.id,
            model_id=model.id,
            title=body.title or a.name,
            configuration=frozen,
            knowledge_count=len(native.get("knowledge_sources", [])),
            request_key=str(body.request_id),
            creation_fingerprint=mark,
        )
        db.add(s)
        db.flush()
        try:
            document_count = pin_corpus(db, s, native.get("knowledge_sources", []))
        except HTTPException:
            db.rollback()
            audit(
                db,
                request,
                "knowledge.session_denied",
                "denied",
                user.id,
                "knowledge_session",
                {"reason": "invalid_knowledge_binding"},
                workspace_id=wid,
            )
            db.commit()
            raise
        s.configuration = {
            **frozen,
            "knowledge": {"sourceCount": s.knowledge_count, "documentCount": document_count},
        }
        audit(
            db,
            request,
            "playground.session_created",
            "success",
            user.id,
            s.id,
            {"session_id": s.id},
            workspace_id=wid,
        )
        result = session_json(s)
        db.commit()
        return result

    @router.get("/api/workspaces/{wid}/playground/sessions/{sid}")
    def detail(
        wid: WorkspaceId,
        sid: UUID,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        authorize(db, request, user, wid)
        s = owned(db, request, wid, user.id, sid)
        result = {
            "session": session_json(s),
            "runs": [
                run_json(r, db)
                for r in db.scalars(
                    select(PlaygroundRun)
                    .where(PlaygroundRun.session_id == s.id)
                    .order_by(PlaygroundRun.sequence)
                )
            ],
        }
        db.commit()
        return result

    @router.post("/api/workspaces/{wid}/playground/sessions/{sid}/runs", status_code=201)
    async def start_run(
        wid: WorkspaceId,
        sid: UUID,
        body: CreateRun,
        request: Request,
        response: Response,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        authorize(db, request, user, wid, True)
        s = owned(db, request, wid, user.id, sid)
        old = db.scalar(
            select(PlaygroundRun).where(
                PlaygroundRun.session_id == s.id, PlaygroundRun.request_key == str(body.request_id)
            )
        )
        if old:
            if old.prompt != body.prompt:
                raise HTTPException(409, "Run request already used")
            response.status_code = 200
            result = run_json(old, db)
            db.commit()
            return result
        reason = execution_check(
            db,
            wid,
            user.id,
            request.state.auth_session.token_hash,
            s.model_id,
            s.configuration["connection"]["revision"],
        )
        if reason:
            raise HTTPException(
                409,
                "Cannot start run: " + reason.replace("_", " ") + ". Review the session and model settings.",
            )
        agent = db.get(Agent, s.agent_id)
        if not agent or agent.lifecycle == "archived":
            raise HTTPException(409, "Agent is archived")
        active = db.scalar(
            select(func.count())
            .select_from(PlaygroundRun)
            .where(PlaygroundRun.workspace_id == wid, PlaygroundRun.status == "running")
        )
        own = db.scalar(
            select(func.count())
            .select_from(PlaygroundRun)
            .where(
                PlaygroundRun.workspace_id == wid,
                PlaygroundRun.user_id == user.id,
                PlaygroundRun.status == "running",
            )
        )
        if active >= 2 or own:
            raise HTTPException(
                429, "A run is already active for you, or the workspace is busy. Wait or cancel it first."
            )
        count = db.scalar(
            select(func.count()).select_from(PlaygroundRun).where(PlaygroundRun.session_id == s.id)
        )
        history = list(
            db.scalars(
                select(PlaygroundRun).where(
                    PlaygroundRun.session_id == s.id, PlaygroundRun.status == "completed"
                )
            )
        )
        size = (
            sum(len(r.prompt) + len(r.output) for r in history)
            + len(body.prompt)
            + len(s.configuration["agent"]["configuration"]["instructions"])
        )
        if count >= 12 or size > 32000:
            raise HTTPException(422, "Session input limit reached. Start a new session.")
        run = PlaygroundRun(
            session_id=s.id,
            workspace_id=wid,
            user_id=user.id,
            sequence=count + 1,
            request_key=str(body.request_id),
            prompt=body.prompt,
        )
        db.add(run)
        db.flush()
        audit(
            db,
            request,
            "playground.run_started",
            "success",
            user.id,
            run.id,
            {"run_id": run.id, "session_id": s.id},
            workspace_id=wid,
        )
        result = run_json(run, db)
        factory = sessionmaker(db.get_bind(), expire_on_commit=False)
        auth_id = request.state.auth_session.token_hash
        db.commit()
        task = asyncio.create_task(execute(factory, run.id, auth_id))
        tasks.add(task)
        task.add_done_callback(finished)
        return result

    @router.post("/api/workspaces/{wid}/playground/sessions/{sid}/runs/{rid}/cancel")
    def cancel(
        wid: WorkspaceId,
        sid: UUID,
        rid: UUID,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        authorize(db, request, user, wid, True)
        s = owned(db, request, wid, user.id, sid)
        run = db.scalar(
            select(PlaygroundRun)
            .where(PlaygroundRun.id == str(rid), PlaygroundRun.session_id == s.id)
            .with_for_update()
        )
        if not run:
            raise HTTPException(404, "Run not found")
        if run.status == "running":
            run.cancel_requested = True
        audit(
            db,
            request,
            "playground.cancel_requested",
            "success",
            user.id,
            run.id,
            {"run_id": run.id},
            workspace_id=wid,
        )
        result = run_json(run, db)
        db.commit()
        return result

    @router.get("/api/workspaces/{wid}/playground/sessions/{sid}/runs/{rid}/events")
    def events(
        wid: WorkspaceId,
        sid: UUID,
        rid: UUID,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        authorize(db, request, user, wid)
        s = owned(db, request, wid, user.id, sid)
        run = db.scalar(
            select(PlaygroundRun).where(PlaygroundRun.id == str(rid), PlaygroundRun.session_id == s.id)
        )
        if not run:
            raise HTTPException(404, "Run not found")
        factory = sessionmaker(db.get_bind(), expire_on_commit=False)
        uid = user.id
        auth_id = request.state.auth_session.token_hash
        db.commit()

        async def stream():
            previous = None
            started = monotonic()
            while monotonic() - started < 75:
                with factory() as store:
                    store.scalar(select(Workspace).where(Workspace.id == wid).with_for_update())
                    member = store.scalar(
                        select(Membership).where(
                            Membership.workspace_id == wid,
                            Membership.user_id == uid,
                            Membership.status == "active",
                        )
                    )
                    account = store.get(User, uid)
                    auth = store.get(Session, auth_id)
                    if (
                        not member
                        or not account
                        or not account.active
                        or not account.onboarded
                        or not auth
                        or not session_allowed(store, store.get(PlaygroundSession, str(sid)))
                        or timestamp(auth.expires_at) <= now()
                        or timestamp(auth.last_seen_at) + timedelta(minutes=30) <= now()
                    ):
                        yield "event: denied\ndata: {}\n\n"
                        return
                    recover(store, wid)
                    r = store.get(PlaygroundRun, str(rid))
                    payload = run_json(r, store)
                    store.commit()
                encoded = json.dumps(jsonable_encoder(payload), sort_keys=True)
                if encoded != previous:
                    yield f"event: run\ndata: {encoded}\n\n"
                    previous = encoded
                else:
                    yield ": heartbeat\n\n"
                if payload["status"] != "running":
                    return
                await asyncio.sleep(0.25)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-store, no-transform",
                "X-Accel-Buffering": "no",
                "Content-Encoding": "identity",
            },
        )

    return router
