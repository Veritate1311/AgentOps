from uuid import uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy import select

from agentops import main
from agentops.models import AgentVersion, Membership
from tests.test_agents import payload as agent_payload
from tests.test_workspaces import account, call, create


@pytest.fixture
def catalog(client, factory):
    uid, token = account(factory)
    wid = create(client, token, uid).json()["id"]
    return uid, token, wid, f"/api/workspaces/{wid}/models"


def payload(**changes):
    return {
        "name": "Legal model",
        "endpoint": "https://legal-resource.openai.azure.com/openai/v1/",
        "deployment": "legal-chat",
        "request_id": str(uuid4()),
        **changes,
    }


def test_crud_retries_conflicts_and_no_provider_calls(client, catalog, monkeypatch):
    uid, token, wid, base = catalog
    monkeypatch.setattr(
        "httpx2.HTTPTransport.handle_request",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("provider call")),
    )
    # The ASGI test transport remains usable; external HTTP transport is forbidden.
    body = payload()
    r = call(client, token, "POST", base, body)
    assert r.status_code == 201
    a = r.json()
    assert a["endpoint"] == "https://legal-resource.openai.azure.com"
    assert a["apiBaseUrl"].endswith("/openai/v1/")
    assert a["verification"] == "not_verified" and not a["executionEnabled"]
    assert call(client, token, "POST", base, body).json()["id"] == a["id"]
    assert call(client, token, "POST", base, {**body, "name": "Other"}).status_code == 409
    assert call(client, token, "POST", base, payload(name="LEGAL MODEL")).status_code == 409
    assert call(client, token, "GET", base + "?search=Legal").json()["total"] == 1
    assert call(client, token, "GET", base + "?search=%25").json()["total"] == 0
    assert call(client, token, "GET", base + "/" + a["id"]).status_code == 200
    update = {k: v for k, v in body.items() if k != "request_id"} | {"expected_revision": 1, "enabled": False}
    assert call(client, token, "PATCH", base + "/" + a["id"], update).json()["revision"] == 2
    assert call(client, token, "PATCH", base + "/" + a["id"], update).status_code == 409


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://x.openai.azure.com",
        "https://localhost",
        "https://127.0.0.1",
        "https://x.openai.azure.com.evil.test",
        "https://key@x.openai.azure.com",
        "https://x.openai.azure.com?api-key=secret",
        "https://x.openai.azure.com:8443",
        "https://x.openai.azure.com/other",
    ],
)
def test_rejects_unsafe_endpoint_metadata(client, catalog, endpoint):
    _, token, _, base = catalog
    assert call(client, token, "POST", base, payload(endpoint=endpoint)).status_code == 422


@pytest.mark.parametrize("role", ["Agent developer", "Approver", "Viewer"])
def test_members_read_but_only_admin_writes(client, factory, catalog, role):
    uid, token, wid, base = catalog
    a = call(client, token, "POST", base, payload()).json()
    other, raw = account(factory)
    with factory() as db:
        db.add(Membership(user_id=other, workspace_id=wid, role=role, status="active"))
        db.commit()
    assert call(client, raw, "GET", base).status_code == 200
    assert call(client, raw, "GET", base + "/" + a["id"]).status_code == 200
    assert call(client, raw, "POST", base, payload()).status_code == 403
    assert call(client, raw, "GET", f"/api/workspaces/{wid}/model-credential-references").status_code == 403
    with factory() as db:
        db.scalar(select(Membership).where(Membership.user_id == other)).status = "revoked"
        db.commit()
    assert call(client, raw, "GET", base).status_code == 403


def test_credential_bindings_are_workspace_scoped_and_never_exposed(client, catalog, monkeypatch):
    uid, token, wid, base = catalog
    secret = "private-provider-test-key"
    monkeypatch.setattr(
        main.cfg,
        "model_credential_bindings",
        {wid: {"legal-azure": SecretStr(secret)}, str(uuid4()): {"foreign-azure": SecretStr("other-secret")}},
    )
    refs = call(client, token, "GET", f"/api/workspaces/{wid}/model-credential-references")
    assert refs.json() == {"references": ["legal-azure"]}
    a = call(client, token, "POST", base, payload(credential_reference="legal-azure"))
    assert a.json()["credentialState"] == "configured" and secret not in a.text
    assert secret not in call(client, token, "GET", base).text
    assert (
        call(
            client, token, "POST", base, payload(name="Foreign", credential_reference="foreign-azure")
        ).status_code
        == 422
    )
    assert (
        call(
            client, token, "POST", base, payload(name="Session", credential_reference="SESSION_SECRET")
        ).status_code
        == 422
    )
    monkeypatch.setattr(main.cfg, "model_credential_bindings", {})
    assert call(client, token, "GET", base).json()["models"][0]["credentialState"] == "missing"


def test_scoping_csrf_and_agent_binding_snapshot_compatibility(client, factory, catalog):
    uid, token, wid, base = catalog
    assert call(client, token, "GET", "/api/workspaces/" + "x" * 100 + "/models").status_code == 422
    assert call(client, token, "POST", base, payload(), csrf=False).status_code == 403
    model = call(client, token, "POST", base, payload()).json()
    _, outsider = account(factory, platform=True)
    assert call(client, outsider, "GET", base).status_code == 403
    wid2 = create(client, token, uid, name="Other project").json()["id"]
    assert call(client, token, "GET", f"/api/workspaces/{wid2}/models/{model['id']}").status_code == 404
    a_body = agent_payload(native={"instructions": "Review contracts", "model_connection_id": model["id"]})
    foreign = call(client, token, "POST", f"/api/workspaces/{wid2}/agents", a_body)
    assert foreign.status_code == 422
    a = call(client, token, "POST", f"/api/workspaces/{wid}/agents", a_body).json()
    assert a["configuration"]["model_reference"] == "legal-chat"
    assert a["configuration"]["model_connection_revision"] == 1
    v = call(
        client,
        token,
        "POST",
        f"/api/workspaces/{wid}/agents/{a['id']}/versions",
        {"request_id": str(uuid4()), "expected_revision": a["revision"]},
    )
    assert v.status_code == 201
    change = {k: v for k, v in payload().items() if k != "request_id"} | {
        "deployment": "new-deployment",
        "expected_revision": 1,
        "enabled": False,
    }
    assert call(client, token, "PATCH", base + "/" + model["id"], change).status_code == 200
    with factory() as db:
        snap = db.scalar(select(AgentVersion)).snapshot
        assert snap["configuration"]["model_reference"] == "legal-chat"
        assert snap["configuration"]["model_connection_revision"] == 1
    assert (
        call(
            client,
            token,
            "POST",
            f"/api/workspaces/{wid}/agents",
            agent_payload(
                name="Disabled", native={"instructions": "Review", "model_connection_id": model["id"]}
            ),
        ).status_code
        == 422
    )


def test_concurrent_model_edits_have_one_winner(client, factory, catalog):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from fastapi.testclient import TestClient

    if factory.kw["bind"].dialect.name != "postgresql":
        pytest.skip("Requires PostgreSQL row locks")
    _, token, _, base = catalog
    a = call(client, token, "POST", base, payload()).json()
    body = {k: v for k, v in payload().items() if k != "request_id"} | {"expected_revision": 1}
    barrier = Barrier(2)

    def edit(index):
        with TestClient(main.app, base_url="http://localhost:3000") as session:
            barrier.wait(timeout=10)
            return call(
                session, token, "PATCH", base + "/" + a["id"], body | {"model_label": str(index)}
            ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(edit, range(2))) == [200, 409]
