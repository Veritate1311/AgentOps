from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from agentops.models import AuditEvent, Membership, WorkspaceInvitation, now
from tests.test_workspaces import account, call, create


@pytest.fixture
def project(client, factory):
    uid, token = account(factory, name="Owner")
    result = create(client, token, uid)
    assert result.status_code == 201
    return uid, token, result.json()["id"]


def seed(factory, wid, uid, *, action="workspace.update", result="success", time=None, **kwargs):
    with factory() as db:
        e = AuditEvent(
            workspace_id=wid,
            actor_id=uid,
            resource=wid or "authentication",
            action=action,
            result=result,
            created_at=time or now(),
            **kwargs,
        )
        db.add(e)
        db.commit()
        return e.id


def test_real_dashboard_counts_and_redacted_scoped_activity(client, factory, project):
    uid, token, wid = project
    other_id, other = account(factory)
    outside = create(client, other, other_id).json()["id"]
    with factory() as db:
        db.add(Membership(workspace_id=wid, user_id=other_id, role="Viewer", status="active"))
        for status, expired, email_status in [
            ("pending", False, "failed"),
            ("pending", True, "unknown"),
            ("revoked", False, "unknown"),
            ("pending", False, "not_configured"),
        ]:
            db.add(
                WorkspaceInvitation(
                    workspace_id=wid,
                    invited_by=uid,
                    email=f"{uuid4()}@example.test",
                    role="Viewer",
                    status=status,
                    expires_at=now() + timedelta(days=-1 if expired else 1),
                    email_status=email_status,
                )
            )
        db.commit()
    hidden = seed(factory, outside, other_id)
    global_event = seed(factory, None, uid, action="auth.login")
    old = seed(factory, wid, uid, time=now() - timedelta(days=8))
    response = call(client, token, "GET", f"/api/workspaces/{wid}/dashboard")
    assert response.status_code == 200
    data = response.json()
    assert data["activeMembers"] == 2 and data["pendingInvitations"] == 2
    assert data["invitationsNeedingAttention"] == 1 and data["canViewAudit"]
    assert not {hidden, global_event, old} & {e["id"] for e in data["recentActivity"]}
    assert data["recentActivity"][0]["workspaceId"] == wid
    member_data = call(client, other, "GET", f"/api/workspaces/{wid}/dashboard").json()
    assert member_data["activeMembers"] == 2
    assert member_data["pendingInvitations"] is None and member_data["recentActivity"] == []
    assert not member_data["canViewAudit"]


@pytest.mark.parametrize("role", ["Viewer", "Approver", "Agent developer"])
def test_lower_roles_and_global_admin_have_no_implicit_audit_access(client, factory, project, role):
    _, owner, wid = project
    uid, token = account(factory)
    _, operator = account(factory, platform=True)
    with factory() as db:
        db.add(Membership(workspace_id=wid, user_id=uid, role=role, status="active"))
        db.commit()
    path = f"/api/workspaces/{wid}/audit"
    assert call(client, token, "GET", path).status_code == 403
    assert call(client, operator, "GET", path).status_code == 403
    assert call(client, operator, "GET", f"/api/workspaces/{wid}/dashboard").status_code == 403
    assert call(client, owner, "GET", path).status_code == 200
    with factory() as db:
        denied = list(
            db.scalars(
                select(AuditEvent).where(AuditEvent.action == "audit.read", AuditEvent.result == "denied")
            )
        )
        assert len(denied) == 2 and all(e.workspace_id == wid for e in denied)


def test_filter_pagination_stability_and_foreign_cursor_isolation(client, factory, project):
    uid, token, wid = project
    stamp = now() - timedelta(minutes=1)
    ids = [seed(factory, wid, uid, action="membership.change", time=stamp) for _ in range(7)]
    seed(factory, wid, uid, action="membership.change", result="denied", time=stamp)
    seed(factory, wid, uid, action="membership.change", time=stamp - timedelta(days=2))
    path = f"/api/workspaces/{wid}/audit?action=membership.change&result=success&limit=2&since={(stamp - timedelta(days=1)).isoformat().replace('+00:00', 'Z')}"
    seen = []
    cursor = None
    for page in range(5):
        response = call(client, token, "GET", path + (f"&cursor={cursor}" if cursor else ""))
        assert response.status_code == 200
        data = response.json()
        seen.extend(e["id"] for e in data["events"])
        cursor = data["nextCursor"]
        if not cursor:
            break
        if page == 0:
            seed(
                factory, wid, uid, action="membership.change", time=now()
            )  # newer event cannot shift subsequent pages
    assert seen == sorted(ids, reverse=True) and len(seen) == len(set(seen))
    other_id, other = account(factory)
    outside = create(client, other, other_id).json()["id"]
    foreign = seed(factory, outside, other_id, action="membership.change", time=stamp)
    assert call(client, token, "GET", path + f"&cursor={foreign}").status_code == 422
    assert call(client, token, "GET", f"/api/workspaces/{wid}/audit/{foreign}").status_code == 404
    assert call(client, other, "GET", f"/api/workspaces/{wid}/audit").status_code == 403


def test_correlation_detail_redaction_and_no_global_auth_data(client, factory, project):
    uid, token, wid = project
    correlation = str(uuid4())
    event = seed(
        factory,
        wid,
        uid,
        action="membership.change",
        correlation_id=correlation,
        details={
            "before": {"role": "Viewer", "status": "active", "secret": "DO_NOT_EXPOSE"},
            "after": {"role": "Approver", "name": "DO_NOT_EXPOSE"},
            "email_payload": {"secret": "DO_NOT_EXPOSE"},
            "token": "DO_NOT_EXPOSE",
            "provider_error": "DO_NOT_EXPOSE",
            "user_id": uid,
        },
    )
    seed(factory, None, uid, action="auth.login", correlation_id=correlation)
    path = f"/api/workspaces/{wid}/audit"
    response = call(client, token, "GET", path + f"?correlation_id={correlation}")
    assert response.status_code == 200 and len(response.json()["events"]) == 1
    detail = call(client, token, "GET", path + f"/{event}")
    assert detail.status_code == 200 and "DO_NOT_EXPOSE" not in detail.text
    assert detail.json()["actorName"] == "Owner"
    assert detail.json()["changes"] == {
        "before": {"role": "Viewer", "status": "active"},
        "after": {"role": "Approver"},
    }
    assert "name" in detail.json()["fieldsChanged"]
    assert "email" not in detail.json()
    assert detail.json()["references"] == {"user_id": uid}


def test_scoped_audit_writes_and_revoked_admin_cannot_read(client, factory, project):
    uid, token, wid = project
    assert (
        call(
            client,
            token,
            "PATCH",
            f"/api/workspaces/{wid}",
            {"name": "Updated", "description": "Sensitive content"},
        ).status_code
        == 200
    )
    with factory() as db:
        change = db.scalar(select(AuditEvent).where(AuditEvent.action == "workspace.update"))
        assert change.workspace_id == wid
    response = call(client, token, "GET", f"/api/workspaces/{wid}/audit?action=workspace.update")
    assert response.status_code == 200 and "Sensitive content" not in response.text
    with factory() as db:
        m = db.scalar(select(Membership).where(Membership.user_id == uid, Membership.workspace_id == wid))
        m.status = "revoked"
        db.commit()
    assert call(client, token, "GET", f"/api/workspaces/{wid}/audit").status_code == 403
    assert call(client, token, "GET", f"/api/workspaces/{wid}/dashboard").status_code == 403


def test_pagination_and_dates_validated_and_authentication_required(client, factory, project):
    _, token, wid = project
    path = f"/api/workspaces/{wid}/audit"
    assert client.get(path).status_code == 401
    for query in [
        "limit=0",
        "limit=101",
        "cursor=bad",
        "correlation_id=bad",
        "since=2026-01-01T00:00:00",
        "since=2026-12-01T00:00:00Z&until=2026-01-01T00:00:00Z",
    ]:
        assert call(client, token, "GET", path + "?" + query).status_code == 422
