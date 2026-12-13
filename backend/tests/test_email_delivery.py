"""No live Resend calls: exercise HTTP contract, durable attempts and real route authorization."""

from datetime import timedelta
from uuid import uuid4

import httpx2 as httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import select

from agentops import email_delivery, workspaces
from agentops.config import Settings, settings
from agentops.models import AuditEvent, WorkspaceInvitation, now
from tests.test_workspaces import account, call, create


@pytest.fixture
def workspace(client, factory):
    admin_id, admin_token = account(factory)
    response = create(client, admin_token, admin_id)
    assert response.status_code == 201
    return None, None, admin_id, admin_token, response.json()["id"]


@pytest.fixture
def configured(monkeypatch):
    cfg = settings().model_copy(
        update={
            "email_delivery_mode": "resend_test",
            "resend_api_key": "re_test_only_never_real",
            "email_from": "AgentOps <onboarding@resend.dev>",
            "resend_test_recipient": "recipient@example.test",
        }
    )
    monkeypatch.setattr(workspaces, "settings", lambda: cfg)
    return cfg


def invite(client, admin, wid, email="recipient@example.test"):
    return call(
        client, admin, "POST", f"/api/workspaces/{wid}/invitations", {"email": email, "role": "Approver"}
    )


def age_attempt(factory, iid, **changes):
    with factory() as db:
        i = db.get(WorkspaceInvitation, iid)
        i.email_last_attempt_at = now() - timedelta(seconds=61)
        for key, value in changes.items():
            setattr(i, key, value)
        db.commit()


def test_test_mode_never_sends_or_redirects_other_recipients(
    client, factory, workspace, configured, monkeypatch
):
    monkeypatch.setattr(
        email_delivery, "send_email", lambda *a: pytest.fail("Restricted recipient must not reach Resend")
    )
    _, _, _, admin, wid = workspace
    response = invite(client, admin, wid, "other@example.test")
    assert response.status_code == 201
    assert response.json()["emailStatus"] == "restricted"
    assert response.json()["emailErrorCode"] == "test_recipient_only"
    with factory() as db:
        i = db.get(WorkspaceInvitation, response.json()["id"])
        assert i.email_payload is None and i.email_attempt_key is None
    _, recipient = account(factory, email="other@example.test")
    # Delivery restriction does not bypass or break explicit in-app acceptance.
    assert (
        call(client, recipient, "POST", f"/api/me/invitations/{response.json()['id']}/accept").status_code
        == 200
    )


def test_success_resend_cooldown_permissions_and_no_membership(
    client, factory, workspace, configured, monkeypatch
):
    sends = []

    def send(cfg, payload, key):
        sends.append((payload, key))
        return email_delivery.EmailResult("accepted", str(uuid4()))

    monkeypatch.setattr(email_delivery, "send_email", send)
    _, _, _, admin, wid = workspace
    result = invite(client, admin, wid)
    assert result.status_code == 201 and result.json()["emailStatus"] == "accepted"
    iid = result.json()["id"]
    payload, first_key = sends[0]
    assert payload["to"] == ["recipient@example.test"]
    assert "http://localhost:3000/workspaces" in payload["text"]
    assert "Approver" in payload["html"]
    assert "email_payload" not in result.json() and "provider_id" not in result.text
    _, recipient = account(factory, email="recipient@example.test")
    assert call(client, recipient, "GET", f"/api/workspaces/{wid}/access").status_code == 403
    path = f"/api/workspaces/{wid}/invitations/{iid}/send-email"
    assert call(client, recipient, "POST", path).status_code == 403
    assert call(client, admin, "POST", path, csrf=False).status_code == 403
    assert call(client, admin, "POST", path).status_code == 429
    age_attempt(factory, iid)
    assert call(client, admin, "POST", path).json()["emailStatus"] == "accepted"
    assert sends[-1][1] != first_key  # explicit resend is a new email
    assert call(client, admin, "POST", f"/api/workspaces/{wid}/invitations/{iid}/revoke").status_code == 200
    assert call(client, admin, "POST", path).status_code == 409
    with factory() as db:
        assert db.scalar(
            select(AuditEvent).where(AuditEvent.action == "invitation.email", AuditEvent.result == "accepted")
        )


def test_uncertain_result_reuses_persisted_payload_and_key(
    client, factory, workspace, configured, monkeypatch
):
    sends = []

    def send(cfg, payload, key):
        sends.append((payload, key))
        return email_delivery.EmailResult("unknown", error_code="provider_result_unknown")

    monkeypatch.setattr(email_delivery, "send_email", send)
    _, _, _, admin, wid = workspace
    i = invite(client, admin, wid).json()
    assert i["emailStatus"] == "unknown"
    iid = i["id"]
    age_attempt(factory, iid)
    assert (
        call(
            client, admin, "PATCH", f"/api/workspaces/{wid}", {"name": "Renamed", "description": ""}
        ).status_code
        == 200
    )
    path = f"/api/workspaces/{wid}/invitations/{iid}/send-email"
    assert call(client, admin, "POST", path).status_code == 200
    assert sends[0] == sends[1]  # immutable render even if workspace metadata changes
    age_attempt(factory, iid, email_started_at=now() - timedelta(hours=24))
    assert call(client, admin, "POST", path).status_code == 409
    assert len(sends) == 2


def test_rejected_email_preserves_invitation_and_can_retry(
    client, factory, workspace, configured, monkeypatch
):
    monkeypatch.setattr(
        email_delivery,
        "send_email",
        lambda *a: email_delivery.EmailResult("failed", error_code="provider_rejected"),
    )
    _, _, _, admin, wid = workspace
    response = invite(client, admin, wid)
    assert response.status_code == 201 and response.json()["emailStatus"] == "failed"
    iid = response.json()["id"]
    age_attempt(factory, iid)
    monkeypatch.setattr(
        email_delivery, "send_email", lambda *a: email_delivery.EmailResult("accepted", str(uuid4()))
    )
    assert (
        call(client, admin, "POST", f"/api/workspaces/{wid}/invitations/{iid}/send-email").json()[
            "emailStatus"
        ]
        == "accepted"
    )


@pytest.mark.parametrize(
    "status,body,expected",
    [
        (200, {"id": "60105d84-a743-4cc4-aa73-6530430ed1fa"}, "accepted"),
        (200, {"id": None}, "unknown"),
        (403, {"message": "sensitive provider error"}, "failed"),
        (429, {}, "unknown"),
        (503, {}, "unknown"),
    ],
)
def test_http_contract_and_sanitized_errors(configured, monkeypatch, status, body, expected):
    real_client = httpx.Client
    requests = []

    def handler(request):
        requests.append(request)
        assert request.url == "https://api.resend.com/emails"
        assert request.headers["Authorization"] == f"Bearer {configured.resend_api_key}"
        assert request.headers["Idempotency-Key"] == "invitation/attempt-test"
        return httpx.Response(status, json=body)

    monkeypatch.setattr(
        httpx, "Client", lambda **kw: real_client(**kw, transport=httpx.MockTransport(handler))
    )
    result = email_delivery.send_email(
        configured, {"from": configured.email_from, "to": ["recipient@example.test"]}, "attempt-test"
    )
    assert result.status == expected and len(requests) == 1
    assert "sensitive" not in str(result) and configured.resend_api_key not in str(result)


def test_network_timeout_is_unknown(configured, monkeypatch):
    real_client = httpx.Client

    def timeout(request):
        raise httpx.ReadTimeout("sensitive internal error", request=request)

    monkeypatch.setattr(
        httpx, "Client", lambda **kw: real_client(**kw, transport=httpx.MockTransport(timeout))
    )
    assert email_delivery.send_email(configured, {}, "attempt").status == "unknown"


def test_template_escapes_workspace_text(configured):
    from types import SimpleNamespace

    payload = email_delivery.invitation_payload(
        configured,
        SimpleNamespace(email="recipient@example.test", role="Workspace admin", expires_at=now()),
        SimpleNamespace(name='<script>alert("unsafe")</script>'),
    )
    assert "<script>" not in payload["html"]
    assert "&lt;script&gt;" in payload["html"]
    assert "Admin" in payload["text"]


@pytest.mark.parametrize(
    "extra",
    [
        {"resend_api_key": ""},
        {"resend_test_recipient": ""},
        {"email_from": "bad\r\nBcc: unknown@example.test"},
        {"email_delivery_mode": "resend"},
        {
            "app_env": "production",
            "database_url": "postgresql+psycopg://unused",
            "app_base_url": "https://example.test",
            "dev_allowed_emails": "",
        },
    ],
)
def test_email_configuration_fails_closed(configured, extra):
    values = configured.model_dump()
    values.update(extra)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **values)


def test_workspace_send_budget_keeps_new_invitation(client, factory, workspace, configured, monkeypatch):
    configured.email_delivery_mode = "resend"
    configured.email_from = "AgentOps <invites@example.test>"
    sends = []

    def send(*args):
        sends.append(args)
        return email_delivery.EmailResult("accepted", str(uuid4()))

    monkeypatch.setattr(email_delivery, "send_email", send)
    _, _, _, admin, wid = workspace
    for n in range(10):
        result = invite(client, admin, wid, f"recipient{n}@example.test")
        assert result.status_code == 201 and result.json()["emailStatus"] == "accepted"
    result = invite(client, admin, wid, "overflow@example.test")
    assert result.status_code == 201
    assert result.json()["emailErrorCode"] == "email_rate_limited"
    assert len(sends) == 10
    with factory() as db:
        assert db.get(WorkspaceInvitation, result.json()["id"]).status == "pending"


def test_configuration_change_does_not_erase_uncertain_retry(
    client, factory, workspace, configured, monkeypatch
):
    keys = []

    def send(cfg, payload, key):
        keys.append(key)
        return email_delivery.EmailResult("unknown", error_code="provider_result_unknown")

    monkeypatch.setattr(email_delivery, "send_email", send)
    _, _, _, admin, wid = workspace
    result = invite(client, admin, wid).json()
    iid = result["id"]
    configured.resend_test_recipient = "changed@example.test"
    path = f"/api/workspaces/{wid}/invitations/{iid}/send-email"
    restricted = call(client, admin, "POST", path).json()
    assert restricted["emailStatus"] == "unknown"
    assert restricted["emailErrorCode"] == "test_recipient_only"
    configured.resend_test_recipient = "recipient@example.test"
    age_attempt(factory, iid)
    assert call(client, admin, "POST", path).status_code == 200
    assert keys[0] == keys[1]
