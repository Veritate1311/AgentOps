"""Native run investigation with the existing private-conversation access boundary."""

from datetime import timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session as DBSession

from .database import get_db
from .model_connections import WorkspaceId
from .models import Agent, Membership, PlaygroundRun, PlaygroundSession, Workspace, now
from .playground import recover, run_json
from .knowledge_access import session_visibility

RunStatus = Literal["running", "completed", "failed", "cancelled", "interrupted"]


def usage_number(usage, key):
    value = usage.get(key)
    return value if type(value) is int and value >= 0 else None


def summary_row(run, session):
    frozen = session.configuration
    return {
        "id": run.id,
        "sessionId": session.id,
        "agentId": session.agent_id,
        "agentName": frozen["agent"]["name"],
        "version": frozen["version"],
        "agentRevision": frozen["agentRevision"],
        "modelDeployment": frozen["connection"]["deployment"],
        "status": run.status,
        "startedAt": run.started_at,
        "finishedAt": run.finished_at,
        "durationMs": run.duration_ms,
        "totalTokens": usage_number(run.usage, "totalTokens"),
        "errorCode": run.error_code,
        "source": "native_playground",
        "traceId": None,
        "traceCoverage": "not_collected",
        "cost": None,
    }


def observability_router(authenticated, audit):
    router = APIRouter()

    def authorize(db, request, user, wid):
        workspace = db.scalar(select(Workspace).where(Workspace.id == wid).with_for_update())
        membership = db.scalar(
            select(Membership).where(Membership.workspace_id == wid, Membership.user_id == user.id)
        )
        if not workspace or not user.onboarded or not membership or membership.status != "active":
            audit(db, request, "runs.read", "denied", user.id, "native_runs", workspace_id=wid)
            db.commit()
            raise HTTPException(403, "Run investigation access denied")
        recover(db, wid)

    def scope(wid, uid):
        return [
            PlaygroundRun.workspace_id == wid,
            PlaygroundRun.user_id == uid,
            PlaygroundSession.workspace_id == wid,
            PlaygroundSession.user_id == uid,
            session_visibility(),
        ]

    @router.get("/api/workspaces/{wid}/runs")
    def runs(
        wid: WorkspaceId,
        request: Request,
        search: str = Query("", max_length=100),
        status: RunStatus | None = None,
        agent_id: UUID | None = None,
        period: Literal["7d", "30d", "90d", "all"] = "7d",
        limit: int = Query(25, ge=1, le=100),
        offset: int = Query(0, ge=0, le=1000000),
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        authorize(db, request, user, wid)
        filters = scope(wid, user.id)
        if status:
            filters.append(PlaygroundRun.status == status)
        if agent_id:
            filters.append(PlaygroundSession.agent_id == str(agent_id))
        if period != "all":
            filters.append(PlaygroundRun.started_at >= now() - timedelta(days=int(period[:-1])))
        if search.strip():
            value = search.strip().lower()
            filters.append(
                or_(
                    func.lower(PlaygroundRun.id).contains(value, autoescape=True),
                    func.lower(PlaygroundRun.session_id).contains(value, autoescape=True),
                    func.lower(PlaygroundSession.configuration["agent"]["name"].as_string()).contains(
                        value, autoescape=True
                    ),
                )
            )
        join = PlaygroundRun.session_id == PlaygroundSession.id
        aggregate = db.execute(
            select(
                func.count(PlaygroundRun.id),
                func.sum(case((PlaygroundRun.status == "completed", 1), else_=0)),
                func.sum(case((PlaygroundRun.status.in_(["failed", "interrupted"]), 1), else_=0)),
                func.avg(case((PlaygroundRun.duration_ms >= 0, PlaygroundRun.duration_ms), else_=None)),
            )
            .join(PlaygroundSession, join)
            .where(*filters)
        ).one()
        records = db.execute(
            select(PlaygroundRun, PlaygroundSession)
            .join(PlaygroundSession, join)
            .where(*filters)
            .order_by(PlaygroundRun.started_at.desc(), PlaygroundRun.id.desc())
            .limit(limit)
            .offset(offset)
        )
        agents = db.execute(
            select(Agent.id, Agent.name)
            .join(PlaygroundSession, PlaygroundSession.agent_id == Agent.id)
            .join(PlaygroundRun, join)
            .where(*scope(wid, user.id))
            .distinct()
            .order_by(Agent.name, Agent.id)
            .limit(100)
        )
        result = {
            "runs": [summary_row(run, session) for run, session in records],
            "total": aggregate[0],
            "summary": {
                "completed": aggregate[1] or 0,
                "failedOrInterrupted": aggregate[2] or 0,
                "averageDurationMs": aggregate[3],
            },
            "agents": [{"id": aid, "name": name} for aid, name in agents],
            "scope": "your_native_runs",
            "traceCoverage": "not_collected",
        }
        db.commit()
        return result

    @router.get("/api/workspaces/{wid}/runs/{rid}")
    def detail(
        wid: WorkspaceId,
        rid: UUID,
        request: Request,
        user=Depends(authenticated),
        db: DBSession = Depends(get_db),
    ):
        authorize(db, request, user, wid)
        record = db.execute(
            select(PlaygroundRun, PlaygroundSession)
            .join(PlaygroundSession, PlaygroundRun.session_id == PlaygroundSession.id)
            .where(*scope(wid, user.id), PlaygroundRun.id == str(rid))
        ).first()
        if not record:
            raise HTTPException(404, "Run not found")
        run, session = record
        data = run_json(run, db)
        data["usage"] = {
            key: usage_number(run.usage, key) for key in ["inputTokens", "outputTokens", "totalTokens"]
        }
        data["usage"]["truncated"] = run.usage.get("truncated") is True
        timeline = [{"event": "Run started", "at": run.started_at}]
        if run.finished_at:
            timeline.append({"event": "Run " + run.status, "at": run.finished_at})
        result = {
            "run": {**data, **summary_row(run, session)},
            "actor": {"id": user.id, "name": user.name},
            "sessionTitle": session.title,
            "connectionRevision": session.configuration["connection"]["revision"],
            "timeline": timeline,
            "automaticRetries": 0,
        }
        db.commit()
        return result

    return router
