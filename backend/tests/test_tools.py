from uuid import uuid4

import pytest
from sqlalchemy import select

from agentops.models import AuditEvent, Membership, ToolTest, ToolVersion
from tests.test_agents import payload as agent_payload
from tests.test_workspaces import account, call, create


@pytest.fixture
def tools(client, factory):
    uid, token = account(factory)
    wid = create(client, token, uid).json()["id"]
    agent = call(client, token, "POST", f"/api/workspaces/{wid}/agents", agent_payload()).json()
    return uid, token, wid, agent, f"/api/workspaces/{wid}/tools"


def payload(**changes):
    return {
        "name": "Text statistics",
        "kind": "builtin",
        "configuration": {"operation": "text_stats"},
        "request_id": str(uuid4()),
        **changes,
    }


def add(client, token, base, **changes):
    r = call(client, token, "POST", base, payload(**changes))
    assert r.status_code == 201, r.text
    return r.json()


def grant(client, token, base, tool, agent, **changes):
    body = {"reviewed_version": tool["version"], **changes}
    return call(client, token, "PUT", base + f"/{tool['id']}/grants/{agent['id']}", body)


def test_catalog_schema_owner_and_retry_safety(client, factory, tools):
    uid, token, wid, agent, base = tools
    body = payload()
    first = call(client, token, "POST", base, body)
    assert first.status_code == 201
    t = first.json()
    assert t["version"] == 1 and t["input_schema"]["required"] == ["text"]
    assert t["health"] == "local_builtin" and t["playgroundInvocationEnabled"] is False
    assert call(client, token, "POST", base, body).json()["id"] == t["id"]
    assert call(client, token, "POST", base, body | {"name": "Different"}).status_code == 409
    assert call(client, token, "POST", base, payload(name="TEXT STATISTICS")).status_code == 409
    assert (
        call(client, token, "POST", base, payload(name="Bad owner", owner_id=str(uuid4()))).status_code == 422
    )
    assert call(client, token, "GET", base + "?search=%25").json()["total"] == 0
    assert call(client, token, "GET", base + "?kind=http").json()["total"] == 0
    assert call(client, token, "GET", base + "?limit=0").status_code == 422
    assert call(client, token, "POST", base, payload(name="CSRF"), csrf=False).status_code == 403
    assert call(client, token, "GET", base + f"/{t['id']}").json()["grants"] == []


def test_versioned_grants_test_replay_and_privacy(client, factory, tools):
    uid, token, wid, agent, base = tools
    t = add(client, token, base)
    tid = t["id"]
    body = {
        "agent_id": agent["id"],
        "arguments": {"text": "PRIVATE CONTENT hello"},
        "request_id": str(uuid4()),
    }
    assert call(client, token, "POST", base + f"/{tid}/test", body).status_code == 403
    g = grant(client, token, base, t, agent).json()
    assert g["state"] == "configured"
    r = call(client, token, "POST", base + f"/{tid}/test", body)
    assert r.status_code == 201, r.text
    assert r.json()["result"] == {"characters": 21, "words": 3, "lines": 1}
    assert call(client, token, "POST", base + f"/{tid}/test", body).json() == r.json()
    assert (
        call(
            client, token, "POST", base + f"/{tid}/test", body | {"arguments": {"text": "other"}}
        ).status_code
        == 409
    )
    versions = call(client, token, "GET", base + f"/{tid}/versions").json()["versions"]
    old = call(client, token, "GET", base + f"/{tid}/versions/{versions[0]['id']}").json()
    update = {k: v for k, v in payload(description="New description").items() if k != "request_id"} | {
        "expected_version": 1
    }
    changed = call(client, token, "PATCH", base + f"/{tid}", update)
    assert changed.status_code == 200
    t2 = changed.json()
    assert t2["version"] == 2
    assert call(client, token, "PATCH", base + f"/{tid}", update).status_code == 409
    detail = call(client, token, "GET", base + f"/{tid}").json()
    assert detail["grants"][0]["state"] == "review_required"
    assert (
        call(client, token, "POST", base + f"/{tid}/test", body | {"request_id": str(uuid4())}).status_code
        == 403
    )
    assert (
        grant(client, token, base, t2, agent, expected_revision=g["revision"], enabled=False).json()["state"]
        == "revoked"
    )
    assert grant(client, token, base, t2, agent, expected_revision=2).json()["toolVersion"] == 2
    assert call(client, token, "GET", base + f"/{tid}/versions/{versions[0]['id']}").json() == old
    with factory() as db:
        assert len(list(db.scalars(select(ToolVersion)))) == 2
        events = list(db.scalars(select(AuditEvent).where(AuditEvent.action.like("tool.%"))))
        assert "PRIVATE CONTENT" not in str([e.details for e in events])
        stored = db.scalar(select(ToolTest))
        assert "PRIVATE CONTENT" not in str(stored.result) and stored.result["words"] == 3


@pytest.mark.parametrize("role", ["Agent developer", "Approver", "Viewer"])
def test_roles_and_global_admin_isolation(client, factory, tools, role):
    uid, token, wid, agent, base = tools
    t = add(client, token, base)
    grant(client, token, base, t, agent)
    other, raw = account(factory, platform=True)
    assert call(client, raw, "GET", base).status_code == 403
    with factory() as db:
        db.add(Membership(workspace_id=wid, user_id=other, role=role, status="active"))
        db.commit()
    assert call(client, raw, "GET", base).status_code == 200
    assert call(client, raw, "POST", base, payload(name="Denied")).status_code == 403
    assert grant(client, raw, base, t, agent).status_code == 403
    r = call(
        client,
        raw,
        "POST",
        base + f"/{t['id']}/test",
        {"agent_id": agent["id"], "arguments": {"text": "hello"}, "request_id": str(uuid4())},
    )
    assert r.status_code == (201 if role == "Agent developer" else 403)
    with factory() as db:
        db.scalar(select(Membership).where(Membership.user_id == other)).status = "revoked"
        db.commit()
    assert call(client, raw, "GET", base).status_code == 403


def test_external_metadata_never_invokes_and_write_requires_approval(client, tools, monkeypatch):
    uid, token, wid, agent, base = tools
    import httpx2

    monkeypatch.setattr(
        httpx2, "Client", lambda **kw: pytest.fail("Registration must not make outbound calls")
    )
    schema = {"type": "object", "properties": {}, "additionalProperties": False}
    for kind, config in [
        ("http", {"endpoint": "https://api.example.test/tickets", "method": "POST"}),
        ("database", {"connection_label": "Reporting"}),
        ("knowledge", {"source_label": "Handbook"}),
        ("mcp", {"server_label": "Research", "tool_name": "search"}),
    ]:
        t = add(
            client,
            token,
            base,
            name=kind,
            kind=kind,
            configuration=config,
            input_schema=schema,
            output_schema=schema,
        )
        assert t["health"] == "not_verified" and not t["canTest"]
        if kind == "http":
            assert t["effect"] == "write" and t["approvalRequired"]
        grant(client, token, base, t, agent)
        assert (
            call(
                client,
                token,
                "POST",
                base + f"/{t['id']}/test",
                {"agent_id": agent["id"], "request_id": str(uuid4())},
            ).status_code
            == 403
        )


@pytest.mark.parametrize(
    "schema",
    [
        {"type": "invalid"},
        {"type": "object", "$ref": "https://example.test/schema"},
        {"type": "object", "$ref": "#/self"},
        {"type": "object", "$schema": "https://other.test"},
        {"type": "object", "description": "x" * 33000},
    ],
)
def test_invalid_schema_contracts(client, tools, schema):
    _, token, _, _, base = tools
    r = call(
        client,
        token,
        "POST",
        base,
        payload(
            kind="http",
            configuration={"endpoint": "https://example.test/tool"},
            input_schema=schema,
            output_schema={"type": "object"},
        ),
    )
    assert r.status_code == 422


def test_bounds_sensitive_denial_foreign_agents_and_grant_conflicts(client, factory, tools):
    uid, token, wid, agent, base = tools
    t = add(client, token, base)
    tid = t["id"]
    assert grant(client, token, base, t, agent, max_argument_bytes=128).status_code == 201
    assert grant(client, token, base, t, agent, max_argument_bytes=256).status_code == 409
    assert grant(client, token, base, t, agent, expected_revision=99).status_code == 409
    testpath = base + f"/{tid}/test"
    for args in [{"text": "x" * 200}, {"text": 7}, {"unknown": "SECRET"}]:
        assert (
            call(
                client,
                token,
                "POST",
                testpath,
                {"agent_id": agent["id"], "arguments": args, "request_id": str(uuid4())},
            ).status_code
            == 422
        )
    wid2 = create(client, token, uid, name="Other workspace").json()["id"]
    foreign = call(client, token, "POST", f"/api/workspaces/{wid2}/agents", agent_payload()).json()
    assert grant(client, token, base, t, foreign).status_code == 422
    assert call(client, token, "GET", f"/api/workspaces/{wid2}/tools/{tid}").status_code == 404
    high = add(
        client, token, base, name="Sensitive clock", risk="high", configuration={"operation": "utc_time"}
    )
    grant(client, token, base, high, agent)
    assert high["approvalRequired"] and not high["canTest"]
    assert (
        call(
            client,
            token,
            "POST",
            base + f"/{high['id']}/test",
            {"agent_id": agent["id"], "request_id": str(uuid4())},
        ).status_code
        == 403
    )


def test_fixed_builtin_schemas_and_operation_cannot_be_swapped(client, tools):
    _, token, _, _, base = tools
    assert call(client, token, "POST", base, payload(input_schema={"type": "object"})).status_code == 422
    t = add(client, token, base)
    update = {
        k: v for k, v in payload(configuration={"operation": "utc_time"}).items() if k != "request_id"
    } | {"expected_version": 1}
    assert call(client, token, "PATCH", base + f"/{t['id']}", update).status_code == 422


def test_utc_builtin_and_revoked_grant_fail_closed(client, tools):
    from datetime import datetime, timezone

    _, token, _, agent, base = tools
    tool = add(client, token, base, name="UTC", configuration={"operation": "utc_time"})
    g = grant(client, token, base, tool, agent).json()
    body = {"agent_id": agent["id"], "request_id": str(uuid4())}
    path = base + f"/{tool['id']}/test"
    first = call(client, token, "POST", path, body)
    assert first.status_code == 201
    assert datetime.fromisoformat(first.json()["result"]["utc"]).utcoffset() == timezone.utc.utcoffset(None)
    assert call(client, token, "POST", path, body).json() == first.json()
    assert (
        grant(client, token, base, tool, agent, expected_revision=g["revision"], enabled=False).status_code
        == 200
    )
    assert call(client, token, "POST", path, body).status_code == 403


@pytest.mark.parametrize("operation", ["edit", "test"])
def test_concurrent_tool_requests_are_serialized(client, factory, tools, operation):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from fastapi.testclient import TestClient
    from agentops import main

    if factory.kw["bind"].dialect.name != "postgresql":
        pytest.skip("Requires PostgreSQL row locks")
    _, token, _, agent, base = tools
    tool = add(client, token, base)
    grant(client, token, base, tool, agent)
    barrier = Barrier(2)
    rid = str(uuid4())

    def run(index):
        with TestClient(main.app, base_url="http://localhost:3000") as session:
            barrier.wait(timeout=10)
            if operation == "edit":
                body = {k: v for k, v in payload(description=str(index)).items() if k != "request_id"} | {
                    "expected_version": 1
                }
                return call(session, token, "PATCH", base + f"/{tool['id']}", body).status_code
            return call(
                session,
                token,
                "POST",
                base + f"/{tool['id']}/test",
                {"agent_id": agent["id"], "arguments": {"text": "hello"}, "request_id": rid},
            ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(run, range(2))) == ([200, 409] if operation == "edit" else [200, 201])
