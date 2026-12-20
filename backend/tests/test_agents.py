import copy
from uuid import uuid4

import pytest
from sqlalchemy import select

from agentops import main
from agentops.models import Agent, Membership
from tests.test_workspaces import account, call, create


@pytest.fixture
def registry(client, factory):
    uid, token = account(factory, name="Agent owner")
    wid = create(client, token, uid).json()["id"]
    return uid, token, wid


def payload(**extra):
    return {
        "name": "Contract analysis",
        "kind": "native",
        "native": {
            "instructions": "Review contracts and cite evidence.",
            "model_reference": "legal-model",
            "temperature": 0.2,
            "max_output_tokens": 2048,
        },
        "request_id": str(uuid4()),
        **extra,
    }


def add(client, token, wid, **extra):
    r = call(client, token, "POST", f"/api/workspaces/{wid}/agents", payload(**extra))
    assert r.status_code == 201, r.text
    return r.json()


def update_body(a, **changes):
    return {
        "name": a["name"],
        "description": a["description"],
        "kind": a["kind"],
        "owner_id": a["ownerId"],
        "risk": a["risk"],
        "tags": a["tags"],
        a["kind"] if a["kind"] == "native" else "external": a["configuration"],
        "expected_revision": a["revision"],
        "lifecycle": a["lifecycle"],
        **changes,
    }


def test_creation_is_retry_safe_and_workspace_unique(client, factory, registry):
    uid, token, wid = registry
    body = payload()
    base = f"/api/workspaces/{wid}/agents"
    a = call(client, token, "POST", base, body)
    assert a.status_code == 201 and a.json()["lifecycle"] == "draft"
    assert not a.json()["executionEnabled"] and a.json()["latestVersion"] is None
    again = call(client, token, "POST", base, body)
    assert again.status_code == 200 and again.json()["id"] == a.json()["id"]
    assert call(client, token, "POST", base, {**body, "name": "different"}).status_code == 409
    assert call(client, token, "POST", base, payload(name=" contract ANALYSIS ")).status_code == 409
    wid2 = create(client, token, uid, name="Another team").json()["id"]
    assert call(client, token, "POST", f"/api/workspaces/{wid2}/agents", payload()).status_code == 201
    with factory() as db:
        assert db.scalar(select(Agent).where(Agent.id == a.json()["id"])).owner_id == uid


def test_external_registration_is_not_connectivity_or_governance(client, registry, monkeypatch):
    _, token, wid = registry
    import httpx2

    monkeypatch.setattr(
        httpx2, "Client", lambda **kw: pytest.fail("Registration must not make outbound calls")
    )
    body = {
        "name": "Legal research",
        "kind": "external",
        "external": {
            "framework": "Custom Python",
            "platform": "Existing Azure app",
            "endpoint": "https://agents.example.test/research",
            "declared_capabilities": ["traces", "usage"],
        },
        "request_id": str(uuid4()),
    }
    r = call(client, token, "POST", f"/api/workspaces/{wid}/agents", body)
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["lifecycle"] == "registered" and data["coverage"] == "not_connected"
    assert data["telemetryVerified"] is False and data["policyEnforcement"] == "not_enforced"
    assert data["configuration"]["declared_capabilities"] == ["traces", "usage"]


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://agents.example.test",
        "https://user:secret@agents.example.test",
        "https://@agents.example.test",
        "https://example.test?a=secret",
        "https://example.test#key",
        "https://127.0.0.1/",
        "https://localhost/",
        "https://[::1]/",
        "https://example.test:99999/",
    ],
)
def test_external_endpoint_rejects_unsafe_metadata(client, registry, endpoint):
    _, token, wid = registry
    body = {
        "name": "Bad endpoint",
        "kind": "external",
        "external": {"endpoint": endpoint},
        "request_id": str(uuid4()),
    }
    assert call(client, token, "POST", f"/api/workspaces/{wid}/agents", body).status_code == 422


@pytest.mark.parametrize("role", ["Viewer", "Approver", "Agent developer"])
def test_permissions_and_no_cross_workspace_or_global_access(client, factory, registry, role):
    owner, admin, wid = registry
    a = add(client, admin, wid)
    uid, token = account(factory)
    _, operator = account(factory, platform=True)
    with factory() as db:
        db.add(Membership(workspace_id=wid, user_id=uid, role=role, status="active"))
        db.commit()
    base = f"/api/workspaces/{wid}/agents"
    assert call(client, token, "GET", base).status_code == 200
    assert call(client, operator, "GET", base).status_code == 403
    created = call(client, token, "POST", base, payload(name="My agent"))
    assert created.status_code == (201 if role == "Agent developer" else 403)
    body = update_body(a, description="A change")
    assert call(client, token, "PATCH", f"{base}/{a['id']}", body).status_code == (
        200 if role == "Agent developer" else 403
    )
    if role == "Agent developer":
        assert (
            call(client, token, "POST", base, payload(name="Foreign owner", owner_id=owner)).status_code
            == 403
        )
    outsider, outside = account(factory)
    otherwid = create(client, outside, outsider).json()["id"]
    assert call(client, outside, "GET", f"{base}/{a['id']}").status_code == 403
    assert call(client, outside, "GET", f"/api/workspaces/{otherwid}/agents/{a['id']}").status_code == 404
    with factory() as db:
        m = db.scalar(select(Membership).where(Membership.workspace_id == wid, Membership.user_id == uid))
        m.status = "revoked"
        db.commit()
    assert call(client, token, "GET", base).status_code == 403


def test_owner_must_be_active_workspace_member_and_csrf(client, factory, registry):
    _, token, wid = registry
    outsider, _ = account(factory)
    base = f"/api/workspaces/{wid}/agents"
    assert call(client, token, "POST", base, payload(owner_id=outsider)).status_code == 422
    assert call(client, token, "POST", base, payload(), csrf=False).status_code == 403
    assert client.get(base).status_code == 401


def test_versions_are_immutable_retry_safe_and_conflict_checked(client, factory, registry):
    _, token, wid = registry
    a = add(client, token, wid)
    base = f"/api/workspaces/{wid}/agents/{a['id']}"
    body = {"expected_revision": a["revision"], "request_id": str(uuid4()), "note": "Initial"}
    result = call(client, token, "POST", base + "/versions", body)
    assert result.status_code == 201, result.text
    v1 = result.json()["version"]
    current = result.json()["agent"]
    original = copy.deepcopy(v1)
    retry = call(client, token, "POST", base + "/versions", body)
    assert retry.status_code == 200 and retry.json()["version"]["id"] == v1["id"]
    assert not current["hasUnversionedChanges"]
    assert call(client, token, "POST", base + "/versions", {**body, "note": "changed"}).status_code == 409
    assert call(client, token, "PATCH", base, update_body(a, description="Stale")).status_code == 409
    config = {**current["configuration"], "instructions": "Revised instructions"}
    edited = call(client, token, "PATCH", base, update_body(current, native=config))
    assert edited.status_code == 200 and edited.json()["hasUnversionedChanges"]
    v2 = call(
        client,
        token,
        "POST",
        base + "/versions",
        {"expected_revision": edited.json()["revision"], "request_id": str(uuid4())},
    )
    assert v2.status_code == 201 and v2.json()["version"]["number"] == 2
    old = call(client, token, "GET", base + f"/versions/{v1['id']}").json()
    assert old == original
    assert call(client, token, "PATCH", base + f"/versions/{v1['id']}", {"note": "tamper"}).status_code == 405
    assert call(client, token, "DELETE", base + f"/versions/{v1['id']}").status_code == 405
    page = call(client, token, "GET", base + "/versions?limit=1").json()
    assert "snapshot" not in page["versions"][0] and page["nextBefore"] == 2
    older = call(client, token, "GET", base + "/versions?limit=1&before=2").json()
    assert older["versions"][0]["number"] == 1


def test_archive_filters_and_validation(client, registry):
    _, token, wid = registry
    a = add(client, token, wid, tags=["Legal", "legal"], risk="high")
    base = f"/api/workspaces/{wid}/agents"
    assert a["tags"] == ["legal"]
    assert call(client, token, "GET", base + "?search=contract&kind=native&risk=high").json()["total"] == 1
    assert call(client, token, "GET", base + "?search=%25").json()["total"] == 0
    a = call(client, token, "PATCH", base + f"/{a['id']}", update_body(a, lifecycle="archived")).json()
    assert call(client, token, "GET", base + "?lifecycle=draft").json()["total"] == 0
    assert (
        call(
            client,
            token,
            "POST",
            base + f"/{a['id']}/versions",
            {"expected_revision": a["revision"], "request_id": str(uuid4())},
        ).status_code
        == 409
    )
    assert (
        call(
            client, token, "POST", base, payload(native={"instructions": "", "model_reference": "m"})
        ).status_code
        == 422
    )
    assert call(client, token, "POST", base, payload(admin=True)).status_code == 422


def test_concurrent_edits_do_not_overwrite_newer_revision(client, factory, registry):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from fastapi.testclient import TestClient

    if factory.kw["bind"].dialect.name != "postgresql":
        pytest.skip("Requires PostgreSQL row locks")
    _, admin, wid = registry
    a = add(client, admin, wid)
    tokens = []
    with factory() as db:
        for _ in range(2):
            uid, token = account(factory)
            db.add(Membership(workspace_id=wid, user_id=uid, role="Agent developer", status="active"))
            tokens.append(token)
        db.commit()
    barrier = Barrier(2)

    def edit(args):
        index, token = args
        with TestClient(main.app, base_url="http://localhost:3000") as session:
            barrier.wait(timeout=10)
            return call(
                session,
                token,
                "PATCH",
                f"/api/workspaces/{wid}/agents/{a['id']}",
                update_body(a, description=f"Edit {index}"),
            ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(edit, enumerate(tokens))) == [200, 409]
