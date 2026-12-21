import asyncio
import json
import time
from datetime import timedelta
from uuid import uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy import select

from agentops import main, native_runtime
from agentops.models import AgentVersion, AuditEvent, Membership, PlaygroundRun, PlaygroundSession, now
from agentops.models import Session as AuthSession, User
from tests.test_workspaces import account, call, create
from tests.test_agents import payload as agent_payload
from tests.test_model_connections import payload as model_payload


@pytest.fixture
def playground(client, factory, monkeypatch):
    async def deny_provider(*args):
        raise AssertionError("Unexpected outbound provider invocation")
        yield

    monkeypatch.setattr(native_runtime, "azure_stream", deny_provider)
    uid, token = account(factory)
    wid = create(client, token, uid).json()["id"]
    model = call(client, token, "POST", f"/api/workspaces/{wid}/models", model_payload()).json()
    model = call(
        client,
        token,
        "PATCH",
        f"/api/workspaces/{wid}/models/{model['id']}",
        {k: v for k, v in model_payload(credential_reference="test-key").items() if k != "request_id"}
        | {"credential_reference": "", "expected_revision": 1},
    ).json()
    monkeypatch.setattr(
        main.cfg, "model_credential_bindings", {wid: {"test-key": SecretStr("test-only-provider-key")}}
    )
    model = call(
        client,
        token,
        "PATCH",
        f"/api/workspaces/{wid}/models/{model['id']}",
        {k: v for k, v in model_payload(credential_reference="test-key").items() if k != "request_id"}
        | {"expected_revision": model["revision"]},
    ).json()
    agent = call(
        client,
        token,
        "POST",
        f"/api/workspaces/{wid}/agents",
        agent_payload(native={"instructions": "Cite evidence.", "model_connection_id": model["id"]}),
    ).json()
    monkeypatch.setattr(main.cfg, "playground_enabled", False)
    return uid, token, wid, model, agent, f"/api/workspaces/{wid}/playground"


def session(client, token, base, agent, **changes):
    body = {"agent_id": agent["id"], "request_id": str(uuid4()), **changes}
    response = call(client, token, "POST", base + "/sessions", body)
    assert response.status_code == 201, response.text
    return response.json()


def wait(factory, rid):
    for _ in range(150):
        with factory() as db:
            r = db.get(PlaygroundRun, rid)
            if r.status != "running":
                return {"status": r.status, "error": r.error_code, "output": r.output, "usage": r.usage}
        time.sleep(0.03)
    pytest.fail("run did not finish")


def require_pg(factory):
    if factory.kw["bind"].dialect.name != "postgresql":
        pytest.skip("Async execution integration uses isolated PostgreSQL")


def test_sessions_pin_configuration_and_retries_without_executing(client, factory, playground):
    uid, token, wid, model, agent, base = playground
    body = {"agent_id": agent["id"], "request_id": str(uuid4())}
    first = call(client, token, "POST", base + "/sessions", body)
    assert first.status_code == 201
    sid = first.json()["id"]
    assert call(client, token, "POST", base + "/sessions", body).json()["id"] == sid
    assert call(client, token, "POST", base + "/sessions", body | {"title": "different"}).status_code == 409
    assert call(client, token, "GET", base).json()["executionEnabled"] is False
    blocked = call(
        client, token, "POST", base + f"/sessions/{sid}/runs", {"prompt": "Hello", "request_id": str(uuid4())}
    )
    assert blocked.status_code == 409 and "execution disabled" in blocked.text
    with factory() as db:
        assert not list(db.scalars(select(PlaygroundRun)))
        assert (
            db.get(PlaygroundSession, sid).configuration["agent"]["configuration"]["instructions"]
            == "Cite evidence."
        )
    assert call(client, token, "GET", base + f"/sessions/{sid}").json()["runs"] == []


def test_private_sessions_roles_workspace_and_csrf(client, factory, playground):
    uid, token, wid, model, agent, base = playground
    s = session(client, token, base, agent)
    other, raw = account(factory, platform=True)
    assert call(client, raw, "GET", base).status_code == 403
    with factory() as db:
        db.add(Membership(user_id=other, workspace_id=wid, role="Viewer", status="active"))
        db.commit()
    assert call(client, raw, "GET", base).json()["sessions"] == []
    assert call(client, raw, "GET", base + f"/sessions/{s['id']}").status_code == 404
    assert (
        call(
            client, raw, "POST", base + "/sessions", {"agent_id": agent["id"], "request_id": str(uuid4())}
        ).status_code
        == 403
    )
    assert (
        call(
            client,
            token,
            "POST",
            base + "/sessions",
            {"agent_id": agent["id"], "request_id": str(uuid4())},
            csrf=False,
        ).status_code
        == 403
    )
    wid2 = create(client, token, uid, name="Other").json()["id"]
    assert (
        call(client, token, "GET", f"/api/workspaces/{wid2}/playground/sessions/{s['id']}").status_code == 404
    )


def test_model_drift_and_historical_version_are_not_silently_upgraded(client, factory, playground):
    uid, token, wid, model, agent, base = playground
    v = call(
        client,
        token,
        "POST",
        f"/api/workspaces/{wid}/agents/{agent['id']}/versions",
        {"request_id": str(uuid4()), "expected_revision": agent["revision"]},
    ).json()["version"]
    body = {k: v for k, v in model_payload().items() if k != "request_id"} | {
        "expected_revision": model["revision"],
        "deployment": "changed",
    }
    assert (
        call(client, token, "PATCH", f"/api/workspaces/{wid}/models/{model['id']}", body).status_code == 200
    )
    assert (
        call(
            client,
            token,
            "POST",
            base + "/sessions",
            {"agent_id": agent["id"], "version_id": v["id"], "request_id": str(uuid4())},
        ).status_code
        == 409
    )
    with factory() as db:
        assert db.get(AgentVersion, v["id"]).snapshot["configuration"]["model_reference"] == "legal-chat"


def test_stale_worker_recovery(client, factory, playground):
    uid, token, wid, model, agent, base = playground
    s = session(client, token, base, agent)
    with factory() as db:
        run = PlaygroundRun(
            session_id=s["id"],
            workspace_id=wid,
            user_id=uid,
            sequence=1,
            request_key=str(uuid4()),
            prompt="old",
            heartbeat_at=now() - timedelta(seconds=100),
        )
        db.add(run)
        db.commit()
        rid = run.id
    result = call(client, token, "GET", base + f"/sessions/{s['id']}").json()["runs"][0]
    assert (
        result["id"] == rid
        and result["status"] == "interrupted"
        and result["errorCode"] == "worker_interrupted"
    )


def test_real_graph_streaming_history_and_idempotency(client, factory, playground, monkeypatch):
    require_pg(factory)
    uid, token, wid, model, agent, base = playground
    monkeypatch.setattr(main.cfg, "playground_enabled", True)
    prompts = []

    async def provider(connection, messages, config):
        prompts.append(messages)
        yield {"delta": "Evidence "}
        yield {"delta": "reviewed."}
        yield {"usage": {"inputTokens": 10, "outputTokens": 3, "totalTokens": 13}}

    monkeypatch.setattr(native_runtime, "azure_stream", provider)
    s = session(client, token, base, agent)
    path = base + f"/sessions/{s['id']}/runs"
    body = {"prompt": "Review clause 1", "request_id": str(uuid4())}
    first = call(client, token, "POST", path, body)
    assert first.status_code == 201, first.text
    result = wait(factory, first.json()["id"])
    assert result["status"] == "completed" and result["output"] == "Evidence reviewed."
    assert result["usage"]["totalTokens"] == 13
    assert call(client, token, "POST", path, body).json()["id"] == first.json()["id"]
    assert len(prompts) == 1
    second = call(client, token, "POST", path, {"prompt": "And clause 2?", "request_id": str(uuid4())})
    assert wait(factory, second.json()["id"])["status"] == "completed"
    assert [m["role"] for m in prompts[1]] == ["system", "user", "assistant", "user"]
    events = call(client, token, "GET", path + f"/{first.json()['id']}/events")
    assert "no-transform" in events.headers["cache-control"]
    assert "event: run" in events.text and '"status": "completed"' in events.text
    with factory() as db:
        events = list(db.scalars(select(AuditEvent).where(AuditEvent.action.like("playground.%"))))
        assert "Review clause" not in json.dumps([e.details for e in events])


@pytest.mark.parametrize("outcome", ["timeout", "provider_error", "worker_interrupted", "output_limit"])
def test_terminal_failures_preserve_safe_status(client, factory, playground, monkeypatch, outcome):
    require_pg(factory)
    uid, token, wid, model, agent, base = playground
    monkeypatch.setattr(main.cfg, "playground_enabled", True)
    monkeypatch.setattr(main.cfg, "playground_timeout_seconds", 1)

    async def provider(*args):
        if outcome == "timeout":
            await asyncio.sleep(5)
        if outcome == "provider_error":
            raise RuntimeError("PRIVATE PROVIDER SECRET")
        if outcome == "worker_interrupted":
            raise asyncio.CancelledError()
        yield {"delta": "x" * 32001}

    monkeypatch.setattr(native_runtime, "azure_stream", provider)
    s = session(client, token, base, agent)
    r = call(
        client,
        token,
        "POST",
        base + f"/sessions/{s['id']}/runs",
        {"prompt": "Hi", "request_id": str(uuid4())},
    )
    result = wait(factory, r.json()["id"])
    assert result["error"] == outcome
    assert result["status"] != "completed" and len(result["output"]) <= 32000
    assert "PRIVATE" not in call(client, token, "GET", base + f"/sessions/{s['id']}").text


def test_cancel_and_concurrency_limit(client, factory, playground, monkeypatch):
    require_pg(factory)
    uid, token, wid, model, agent, base = playground
    monkeypatch.setattr(main.cfg, "playground_enabled", True)

    async def provider(*args):
        yield {"delta": "Partial response"}
        await asyncio.sleep(10)

    monkeypatch.setattr(native_runtime, "azure_stream", provider)
    s = session(client, token, base, agent)
    path = base + f"/sessions/{s['id']}/runs"
    body = {"prompt": "Hi", "request_id": str(uuid4())}
    first = call(client, token, "POST", path, body).json()
    assert call(client, token, "POST", path, body).json()["id"] == first["id"]
    assert call(client, token, "POST", path, body | {"request_id": str(uuid4())}).status_code == 429
    assert call(client, token, "POST", path + f"/{first['id']}/cancel", {}).json()["cancelRequested"]
    assert wait(factory, first["id"])["status"] == "cancelled"


@pytest.mark.parametrize("reason", ["revoked", "expired", "logged_out", "account_disabled"])
def test_membership_revocation_stops_active_execution(client, factory, playground, monkeypatch, reason):
    require_pg(factory)
    uid, token, wid, model, agent, base = playground
    monkeypatch.setattr(main.cfg, "playground_enabled", True)

    async def provider(*args):
        yield {"delta": "Partial"}
        await asyncio.sleep(10)

    monkeypatch.setattr(native_runtime, "azure_stream", provider)
    s = session(client, token, base, agent)
    r = call(
        client,
        token,
        "POST",
        base + f"/sessions/{s['id']}/runs",
        {"prompt": "Hi", "request_id": str(uuid4())},
    ).json()
    with factory() as db:
        if reason == "expired":
            db.get(AuthSession, main.digest(token)).expires_at = now() - timedelta(seconds=1)
        elif reason == "logged_out":
            db.delete(db.get(AuthSession, main.digest(token)))
        elif reason == "account_disabled":
            db.get(User, uid).active = False
        else:
            db.scalar(
                select(Membership).where(Membership.workspace_id == wid, Membership.user_id == uid)
            ).status = "revoked"
        db.commit()
    assert wait(factory, r["id"])["error"] == "access_lost"
    assert call(client, token, "GET", base + f"/sessions/{s['id']}").status_code in {401, 403}


def test_graph_disables_external_tracing(monkeypatch):
    monkeypatch.setenv("LANGSMITH_TRACING", "true")

    async def provider(*args):
        yield {"delta": "local only"}

    monkeypatch.setattr(native_runtime, "azure_stream", provider)

    async def run():
        return [event async for event in native_runtime.graph_stream({}, [], {})]

    assert asyncio.run(run()) == [{"delta": "local only"}]


def test_sdk_contract_is_offline_bounded_and_does_not_follow_redirects(monkeypatch):
    import socket
    import httpx2

    wid = str(uuid4())
    monkeypatch.setattr(main.cfg, "playground_enabled", True)
    monkeypatch.setattr(main.cfg, "model_credential_bindings", {wid: {"key": SecretStr("offline-test-key")}})
    monkeypatch.setattr(main.cfg, "playground_max_output_tokens", 32)
    requests = []

    def handler(request):
        requests.append(request)
        body = json.loads(request.content)
        assert body["model"] == "deployment-name" and body["max_completion_tokens"] == 32
        assert body["stream_options"]["include_usage"] is True
        chunk = {
            "id": "test",
            "object": "chat.completion.chunk",
            "created": 1,
            "model": "deployment-name",
            "choices": [{"index": 0, "delta": {"content": "Offline result"}, "finish_reason": None}],
        }
        return httpx2.Response(
            200,
            headers={"content-type": "text/event-stream"},
            text="data: " + json.dumps(chunk) + "\n\ndata: [DONE]\n\n",
        )

    def client(**kwargs):
        assert kwargs == {"follow_redirects": False, "trust_env": False}
        return httpx2.AsyncClient(transport=httpx2.MockTransport(handler), **kwargs)

    monkeypatch.setattr(native_runtime, "DefaultAsyncHttpx2Client", client)

    async def run():
        async def dns(*args, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))]

        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", dns)
        return [
            e
            async for e in native_runtime.azure_stream(
                {
                    "workspaceId": wid,
                    "endpoint": "https://legal.openai.azure.com",
                    "deployment": "deployment-name",
                    "credentialReference": "key",
                },
                [{"role": "user", "content": "Hi"}],
                {"temperature": 0.2, "max_output_tokens": 2048},
            )
        ]

    assert asyncio.run(run()) == [{"delta": "Offline result"}]
    assert len(requests) == 1


def test_run_admission_limits_and_missing_credentials(client, factory, playground, monkeypatch):
    uid, token, wid, model, agent, base = playground
    s = session(client, token, base, agent)
    path = base + f"/sessions/{s['id']}/runs"
    assert (
        call(client, token, "POST", path, {"prompt": "x" * 8001, "request_id": str(uuid4())}).status_code
        == 422
    )
    monkeypatch.setattr(main.cfg, "playground_enabled", True)
    with factory() as db:
        for number in range(1, 13):
            db.add(
                PlaygroundRun(
                    session_id=s["id"],
                    workspace_id=wid,
                    user_id=uid,
                    sequence=number,
                    request_key=str(uuid4()),
                    prompt="old",
                    status="failed",
                )
            )
        db.commit()
    assert call(client, token, "POST", path, {"prompt": "Hi", "request_id": str(uuid4())}).status_code == 422
    s2 = session(client, token, base, agent)
    monkeypatch.setattr(main.cfg, "model_credential_bindings", {})
    blocked = call(
        client,
        token,
        "POST",
        base + f"/sessions/{s2['id']}/runs",
        {"prompt": "Hi", "request_id": str(uuid4())},
    )
    assert blocked.status_code == 409 and "credentials missing" in blocked.text
