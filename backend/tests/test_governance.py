from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4
import secrets

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from agentops import governance, main
from agentops.models import (
    ApprovalProposal,
    ApprovalDecision,
    AuditEvent,
    Membership,
    now,
    Session as AuthSession,
)
from tests.test_agents import payload as agent_payload
from tests.test_tools import payload as tool_payload
from tests.test_workspaces import account, call, create


@pytest.fixture
def approvals(client, factory):
    uid, token = account(factory)
    wid = create(client, token, uid).json()["id"]
    agent = call(client, token, "POST", f"/api/workspaces/{wid}/agents", agent_payload()).json()
    tool = call(client, token, "POST", f"/api/workspaces/{wid}/tools", tool_payload(risk="high")).json()
    grant = call(
        client,
        token,
        "PUT",
        f"/api/workspaces/{wid}/tools/{tool['id']}/grants/{agent['id']}",
        {"reviewed_version": 1},
    ).json()
    reviewer, reviewer_token = account(factory)
    with factory() as db:
        db.add(Membership(workspace_id=wid, user_id=reviewer, role="Approver"))
        db.commit()
    return {
        "uid": uid,
        "token": token,
        "wid": wid,
        "agent": agent,
        "tool": tool,
        "grant": grant,
        "reviewer": reviewer,
        "reviewer_token": reviewer_token,
        "base": f"/api/workspaces/{wid}/governance/approvals",
    }


def proposal(client, ctx, **changes):
    body = {
        "agent_id": ctx["agent"]["id"],
        "tool_id": ctx["tool"]["id"],
        "arguments": {"text": "PRIVATE proposal text"},
        "request_id": str(uuid4()),
        **changes,
    }
    response = call(client, ctx["token"], "POST", ctx["base"], body)
    assert response.status_code == 201, response.text
    return response.json(), body


def action(item, **changes):
    return {
        "expected_revision": item["revision"],
        "action_fingerprint": item["actionFingerprint"],
        "request_id": str(uuid4()),
        **changes,
    }


def approve(client, ctx, item, **changes):
    return call(
        client,
        ctx["reviewer_token"],
        "POST",
        ctx["base"] + f"/{item['id']}/decision",
        action(item, **{"decision": "approve", **changes}),
    )


def test_exact_proposal_approval_resume_retries_and_privacy(client, factory, approvals):
    c = approvals
    item, body = proposal(client, c)
    assert item["status"] == "pending" and not item["canReview"]
    assert call(client, c["token"], "POST", c["base"], body).json() == item
    assert (
        call(client, c["token"], "POST", c["base"], body | {"arguments": {"text": "changed"}}).status_code
        == 409
    )
    listing = call(client, c["reviewer_token"], "GET", c["base"]).json()
    assert (
        listing["total"] == 1 and "PRIVATE" not in str(listing) and "arguments" not in listing["approvals"][0]
    )
    path = c["base"] + "/" + item["id"]
    assert call(client, c["token"], "POST", path + "/resume", action(item)).status_code == 409
    assert (
        call(client, c["token"], "POST", path + "/decision", action(item, decision="approve")).status_code
        == 403
    )
    review_body = action(item, decision="approve", reason="Reviewed exact text")
    approved = call(client, c["reviewer_token"], "POST", path + "/decision", review_body)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved" and approved.json()["result"] is None
    assert call(client, c["reviewer_token"], "POST", path + "/decision", review_body).status_code == 200
    assert approve(client, c, item, decision="reject").status_code == 409
    approved = call(client, c["token"], "GET", path).json()
    resume_body = action(approved)
    first = call(client, c["token"], "POST", path + "/resume", resume_body)
    assert first.status_code == 200 and first.json()["status"] == "completed", first.text
    assert first.json()["result"] == {"characters": 21, "words": 3, "lines": 1}
    assert call(client, c["token"], "POST", path + "/resume", resume_body).json() == first.json()
    assert (
        call(
            client, c["token"], "POST", path + "/resume", resume_body | {"request_id": str(uuid4())}
        ).status_code
        == 409
    )
    assert (
        call(
            client, c["token"], "POST", path + "/resume", resume_body | {"expected_revision": 99}
        ).status_code
        == 409
    )
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(ApprovalDecision)) == 1
        events = str(
            [e.details for e in db.scalars(select(AuditEvent).where(AuditEvent.action.like("approval.%")))]
        )
        assert "PRIVATE" not in events and "Reviewed exact" not in events


@pytest.mark.parametrize("outcome", ["reject", "cancel", "expired"])
def test_terminal_decisions_never_resume(client, factory, approvals, outcome):
    c = approvals
    item, _ = proposal(client, c)
    path = c["base"] + "/" + item["id"]
    if outcome == "reject":
        assert (
            call(
                client, c["reviewer_token"], "POST", path + "/decision", action(item, decision="reject")
            ).status_code
            == 422
        )
        response = call(
            client,
            c["reviewer_token"],
            "POST",
            path + "/decision",
            action(item, decision="reject", reason="Not appropriate"),
        )
        expected = "rejected"
    elif outcome == "cancel":
        response = call(client, c["token"], "POST", path + "/cancel", action(item))
        expected = "cancelled"
    else:
        with factory() as db:
            db.get(ApprovalProposal, item["id"]).expires_at = now() - timedelta(seconds=1)
            db.commit()
        response = call(client, c["token"], "GET", path)
        expected = "expired"
    assert response.status_code == 200 and response.json()["status"] == expected, response.text
    assert call(client, c["token"], "POST", path + "/resume", action(response.json())).status_code == 409
    assert (
        call(
            client,
            c["reviewer_token"],
            "POST",
            path + "/decision",
            action(response.json(), decision="approve"),
        ).status_code
        == 409
    )


@pytest.mark.parametrize("change", ["grant", "tool", "agent", "requester", "reviewer", "arguments"])
def test_live_context_changes_invalidate_approval(client, factory, approvals, change):
    c = approvals
    item, _ = proposal(client, c)
    approved = approve(client, c, item).json()
    if change == "grant":
        response = call(
            client,
            c["token"],
            "PUT",
            f"/api/workspaces/{c['wid']}/tools/{c['tool']['id']}/grants/{c['agent']['id']}",
            {"reviewed_version": 1, "expected_revision": 1, "enabled": False},
        )
        assert response.status_code == 200
    elif change == "tool":
        body = {
            k: v for k, v in tool_payload(risk="high", description="Changed").items() if k != "request_id"
        } | {"expected_version": 1}
        assert (
            call(
                client, c["token"], "PATCH", f"/api/workspaces/{c['wid']}/tools/{c['tool']['id']}", body
            ).status_code
            == 200
        )
    elif change == "agent":
        from agentops.models import Agent

        with factory() as db:
            db.get(Agent, c["agent"]["id"]).revision += 1
            db.commit()
    elif change in {"requester", "reviewer"}:
        uid = c["uid"] if change == "requester" else c["reviewer"]
        with factory() as db:
            db.scalar(
                select(Membership).where(Membership.user_id == uid, Membership.workspace_id == c["wid"])
            ).role = "Viewer"
            db.commit()
    else:
        with factory() as db:
            db.get(ApprovalProposal, item["id"]).arguments = {"text": "tampered"}
            db.commit()
    refreshed = call(client, c["token"], "GET", c["base"] + "/" + item["id"])
    assert refreshed.status_code == 200 and refreshed.json()["status"] == "invalidated", refreshed.text
    resumed = call(client, c["token"], "POST", c["base"] + f"/{item['id']}/resume", action(approved))
    assert resumed.status_code in {403, 409}
    assert refreshed.json()["result"] is None


def test_roles_isolation_and_input_tampering(client, factory, approvals):
    c = approvals
    item, body = proposal(client, c)
    stranger, stranger_token = account(factory, platform=True)
    assert call(client, stranger_token, "GET", c["base"]).status_code == 403
    with factory() as db:
        db.add(Membership(workspace_id=c["wid"], user_id=stranger, role="Agent developer"))
        db.commit()
    assert call(client, stranger_token, "GET", c["base"]).json()["total"] == 0
    assert call(client, stranger_token, "GET", c["base"] + "/" + item["id"]).status_code == 404
    assert call(client, c["reviewer_token"], "POST", c["base"], body).status_code == 403
    assert call(client, c["token"], "POST", c["base"], body, csrf=False).status_code == 403
    assert approve(client, c, item, action_fingerprint="0" * 64).status_code == 409
    approved = approve(client, c, item).json()
    assert (
        call(
            client,
            c["token"],
            "POST",
            c["base"] + f"/{item['id']}/resume",
            action(approved) | {"arguments": {"text": "altered"}},
        ).status_code
        == 422
    )
    assert (
        call(
            client, c["reviewer_token"], "POST", c["base"] + f"/{item['id']}/resume", action(approved)
        ).status_code
        == 403
    )
    assert (
        call(client, c["reviewer_token"], "GET", c["base"] + "?status=approved&limit=1").json()["total"] == 1
    )


def test_request_limits_validation_external_block_and_direct_high_risk_denial(
    client, factory, approvals, monkeypatch
):
    c = approvals
    body = {
        "agent_id": c["agent"]["id"],
        "tool_id": c["tool"]["id"],
        "arguments": {"text": "x"},
        "request_id": str(uuid4()),
    }
    for args in [{"wrong": "PRIVATE"}, {"text": "x" * 8001}, {"text": "€" * 3000}]:
        response = call(client, c["token"], "POST", c["base"], body | {"arguments": args})
        assert response.status_code == 422 and "PRIVATE" not in response.text
    direct = call(
        client,
        c["token"],
        "POST",
        f"/api/workspaces/{c['wid']}/tools/{c['tool']['id']}/test",
        {"agent_id": c["agent"]["id"], "arguments": {"text": "x"}, "request_id": str(uuid4())},
    )
    assert direct.status_code == 403
    monkeypatch.setattr(governance, "MAX_OPEN_REQUESTER", 1)
    proposal(client, c)
    assert call(client, c["token"], "POST", c["base"], body).status_code == 409


@pytest.mark.parametrize("operation", ["decision", "resume", "decision_compete", "resume_compete"])
def test_concurrent_decision_and_resume_are_serialized(client, factory, approvals, monkeypatch, operation):
    if factory.kw["bind"].dialect.name != "postgresql":
        pytest.skip("Requires PostgreSQL row locks")
    c = approvals
    item, _ = proposal(client, c)
    competing = operation.endswith("_compete")
    operation = operation.removesuffix("_compete")
    if operation == "resume":
        item = approve(client, c, item).json()
    body = action(item, **({"decision": "approve"} if operation == "decision" else {}))
    original = governance.execute_builtin
    executions = []

    def execute(name, arguments):
        executions.append(name)
        return original(name, arguments)

    monkeypatch.setattr(governance, "execute_builtin", execute)
    barrier = Barrier(2)
    alternate_token = secrets.token_urlsafe(32)
    original_token = c["reviewer_token"] if operation == "decision" else c["token"]
    actor_id = c["reviewer"] if operation == "decision" else c["uid"]
    with factory() as db:
        db.add(
            AuthSession(
                token_hash=main.digest(alternate_token),
                user_id=actor_id,
                expires_at=now() + timedelta(hours=1),
            )
        )
        db.commit()

    def run(index):
        with TestClient(main.app, base_url="http://localhost:3000") as session:
            barrier.wait(timeout=10)
            return call(
                session,
                original_token if index == 0 else alternate_token,
                "POST",
                c["base"] + f"/{item['id']}/{operation}",
                body | ({"request_id": str(uuid4())} if competing else {}),
            ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(run, range(2))) == ([200, 409] if competing else [200, 200])
    assert len(executions) == (1 if operation == "resume" else 0)


def test_approval_expiry_failure_and_utc_retry_are_terminal(client, factory, approvals, monkeypatch):
    c = approvals
    item, _ = proposal(client, c)
    approved = approve(client, c, item).json()
    with factory() as db:
        db.get(ApprovalProposal, item["id"]).expires_at = now() - timedelta(seconds=1)
        db.commit()
    assert (
        call(client, c["token"], "POST", c["base"] + f"/{item['id']}/resume", action(approved)).status_code
        == 409
    )
    assert call(client, c["token"], "GET", c["base"] + "?status=expired").json()["total"] == 1
    failed, _ = proposal(client, c)
    failed = approve(client, c, failed).json()
    attempts = []

    def fail(*args):
        attempts.append(1)
        raise RuntimeError("PRIVATE exception payload")

    monkeypatch.setattr(governance, "execute_builtin", fail)
    body = action(failed)
    path = c["base"] + f"/{failed['id']}/resume"
    response = call(client, c["token"], "POST", path, body)
    assert response.status_code == 200 and response.json()["status"] == "failed"
    assert response.json()["errorCode"] == "builtin_failed" and "exception payload" not in response.text
    assert call(client, c["token"], "POST", path, body).json() == response.json()
    assert attempts == [1]


def test_external_metadata_and_cross_workspace_payloads_never_get_approval(client, factory, approvals):
    c = approvals
    fields = {
        "name": "External write",
        "kind": "http",
        "configuration": {"endpoint": "https://api.example.test/items", "method": "POST"},
        "input_schema": {"type": "object"},
        "output_schema": {"type": "object"},
        "request_id": str(uuid4()),
    }
    external = call(client, c["token"], "POST", f"/api/workspaces/{c['wid']}/tools", fields).json()
    assert (
        call(
            client,
            c["token"],
            "PUT",
            f"/api/workspaces/{c['wid']}/tools/{external['id']}/grants/{c['agent']['id']}",
            {"reviewed_version": 1},
        ).status_code
        == 201
    )
    body = {
        "tool_id": external["id"],
        "agent_id": c["agent"]["id"],
        "arguments": {},
        "request_id": str(uuid4()),
    }
    assert call(client, c["token"], "POST", c["base"], body).status_code == 422
    outsider, raw = account(factory)
    other = create(client, raw, outsider).json()["id"]
    assert call(client, raw, "POST", f"/api/workspaces/{other}/governance/approvals", body).status_code == 403
    assert (
        call(client, c["token"], "POST", c["base"], body | {"arguments": {"text": "x" * 128000}}).status_code
        == 413
    )


def test_pure_utc_result_is_recovered_instead_of_reexecuted(client, factory, approvals):
    c = approvals
    tool = call(
        client,
        c["token"],
        "POST",
        f"/api/workspaces/{c['wid']}/tools",
        tool_payload(name="Clock", risk="high", configuration={"operation": "utc_time"}),
    ).json()
    call(
        client,
        c["token"],
        "PUT",
        f"/api/workspaces/{c['wid']}/tools/{tool['id']}/grants/{c['agent']['id']}",
        {"reviewed_version": 1},
    )
    item, _ = proposal(client, c, tool_id=tool["id"], arguments={})
    approved = approve(client, c, item).json()
    body = action(approved)
    path = c["base"] + f"/{item['id']}/resume"
    first = call(client, c["token"], "POST", path, body).json()
    assert first["status"] == "completed" and "utc" in first["result"]
    assert call(client, c["token"], "POST", path, body).json()["result"] == first["result"]
