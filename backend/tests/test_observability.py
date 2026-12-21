from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from agentops.models import Membership, PlaygroundRun, PlaygroundSession, now
from tests.test_agents import payload as agent_payload
from tests.test_model_connections import payload as model_payload
from tests.test_workspaces import account, call, create


@pytest.fixture
def history(client, factory):
    uid, token = account(factory, name="Run owner")
    wid = create(client, token, uid).json()["id"]
    model = call(client, token, "POST", f"/api/workspaces/{wid}/models", model_payload()).json()
    agent = call(
        client,
        token,
        "POST",
        f"/api/workspaces/{wid}/agents",
        agent_payload(native={"instructions": "Review", "model_connection_id": model["id"]}),
    ).json()
    s = call(
        client,
        token,
        "POST",
        f"/api/workspaces/{wid}/playground/sessions",
        {"agent_id": agent["id"], "request_id": str(uuid4())},
    ).json()
    ids = []
    with factory() as db:
        for number, (status, duration, usage, days) in enumerate(
            [
                ("completed", 1200, {"inputTokens": 50, "outputTokens": 20, "totalTokens": 70}, 0),
                ("failed", 300, {}, 0),
                ("interrupted", None, {"totalTokens": "invalid"}, 0),
                ("completed", 0, {"totalTokens": 0}, 0),
                ("completed", 500, {"totalTokens": 15}, 40),
            ],
            1,
        ):
            started = now() - timedelta(days=days, minutes=number)
            run = PlaygroundRun(
                session_id=s["id"],
                workspace_id=wid,
                user_id=uid,
                sequence=number,
                request_key=str(uuid4()),
                prompt=f"Private prompt {number}",
                output=f"Private output {number}",
                status=status,
                duration_ms=duration,
                usage=usage,
                error_code="provider_error" if status == "failed" else "",
                started_at=started,
                heartbeat_at=started,
                finished_at=started + timedelta(milliseconds=duration or 0),
            )
            db.add(run)
            db.flush()
            ids.append(run.id)
        db.commit()
    return uid, token, wid, agent, s, ids


def test_filters_summary_pagination_and_no_conversation_in_list(client, history):
    uid, token, wid, agent, s, ids = history
    base = f"/api/workspaces/{wid}/runs"
    r = call(client, token, "GET", base)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["total"] == 4 and data["summary"]["completed"] == 2
    assert data["summary"]["failedOrInterrupted"] == 2
    assert data["summary"]["averageDurationMs"] == 500
    assert "Private prompt" not in r.text and "Private output" not in r.text
    assert data["runs"][0]["agentName"] == agent["name"]
    assert data["runs"][0]["traceId"] is None and data["traceCoverage"] == "not_collected"
    assert call(client, token, "GET", base + "?period=all").json()["total"] == 5
    assert call(client, token, "GET", base + "?status=failed").json()["total"] == 1
    assert call(client, token, "GET", base + f"?agent_id={agent['id']}").json()["total"] == 4
    assert call(client, token, "GET", base + f"?agent_id={uuid4()}").json()["total"] == 0
    assert call(client, token, "GET", base + f"?search={ids[0][:8]}").json()["total"] == 1
    assert call(client, token, "GET", base + f"?search={s['id']}").json()["total"] == 4
    assert call(client, token, "GET", base + "?search=contract%20ANALYSIS").json()["total"] == 4
    assert call(client, token, "GET", base + "?search=%25").json()["total"] == 0
    first = call(client, token, "GET", base + "?limit=2").json()["runs"]
    second = call(client, token, "GET", base + "?limit=2&offset=2").json()["runs"]
    assert len({row["id"] for row in first + second}) == 4


def test_detail_uses_recorded_values_and_unknown_is_not_zero(client, history):
    uid, token, wid, agent, s, ids = history
    base = f"/api/workspaces/{wid}/runs"
    data = call(client, token, "GET", base + "/" + ids[0]).json()
    assert data["run"]["prompt"] == "Private prompt 1"
    assert data["actor"] == {"id": uid, "name": "Run owner"}
    assert data["run"]["agentId"] == agent["id"] and data["run"]["sessionId"] == s["id"]
    assert len(data["timeline"]) == 2 and data["run"]["usage"]["totalTokens"] == 70
    assert data["run"]["cost"] is None
    failed = call(client, token, "GET", base + "/" + ids[1]).json()["run"]
    invalid = call(client, token, "GET", base + "/" + ids[2]).json()["run"]
    zero = call(client, token, "GET", base + "/" + ids[3]).json()["run"]
    assert failed["usage"]["totalTokens"] is None and failed["errorCode"] == "provider_error"
    assert invalid["usage"]["totalTokens"] is None and invalid["durationMs"] is None
    assert zero["usage"]["totalTokens"] == 0 and zero["durationMs"] == 0


def test_private_history_even_for_other_admin_and_global_admin(client, factory, history):
    uid, token, wid, agent, s, ids = history
    other, raw = account(factory, platform=True)
    base = f"/api/workspaces/{wid}/runs"
    assert call(client, raw, "GET", base).status_code == 403
    with factory() as db:
        db.add(Membership(workspace_id=wid, user_id=other, role="Workspace admin", status="active"))
        db.commit()
    assert call(client, raw, "GET", base).json()["total"] == 0
    assert call(client, raw, "GET", base).json()["agents"] == []
    assert call(client, raw, "GET", base + "/" + ids[0]).status_code == 404
    wid2 = create(client, token, uid, name="Other workspace").json()["id"]
    assert call(client, token, "GET", f"/api/workspaces/{wid2}/runs/{ids[0]}").status_code == 404


def test_viewer_can_read_own_history_but_revocation_blocks_it(client, factory, history):
    uid, token, wid, agent, s, ids = history
    base = f"/api/workspaces/{wid}/runs"
    with factory() as db:
        m = db.scalar(select(Membership).where(Membership.user_id == uid, Membership.workspace_id == wid))
        m.role = "Viewer"
        db.commit()
    assert call(client, token, "GET", base + "/" + ids[0]).status_code == 200
    with factory() as db:
        m = db.scalar(select(Membership).where(Membership.user_id == uid, Membership.workspace_id == wid))
        m.status = "revoked"
        db.commit()
    assert call(client, token, "GET", base).status_code == 403
    assert call(client, token, "GET", base + "/" + ids[0]).status_code == 403


@pytest.mark.parametrize(
    "query",
    ["status=bogus", "period=1h", "limit=0", "limit=101", "offset=-1", "agent_id=bad", "search=" + "x" * 101],
)
def test_invalid_filters(client, history, query):
    _, token, wid, _, _, _ = history
    assert call(client, token, "GET", f"/api/workspaces/{wid}/runs?{query}").status_code == 422


def test_stale_recovery_and_frozen_identity(client, factory, history):
    uid, token, wid, agent, s, ids = history
    with factory() as db:
        r = db.get(PlaygroundRun, ids[1])
        r.status = "running"
        r.heartbeat_at = now() - timedelta(seconds=100)
        r.finished_at = None
        stored = db.get(PlaygroundSession, s["id"])
        frozen = dict(stored.configuration)
        frozen["agent"] = {**frozen["agent"], "name": "Original saved agent name"}
        stored.configuration = frozen
        db.commit()
    data = call(client, token, "GET", f"/api/workspaces/{wid}/runs/{ids[1]}").json()
    assert data["run"]["status"] == "interrupted" and data["run"]["errorCode"] == "worker_interrupted"
    assert data["run"]["agentName"] == "Original saved agent name"
