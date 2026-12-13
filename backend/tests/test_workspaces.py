import secrets
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from agentops import main
from agentops.bootstrap_admin import appoint, main as bootstrap
from agentops.models import AuditEvent, Membership, PlatformAdmin, Session, User, Workspace, now


def account(factory, *, platform=False, onboarded=True, active=True, name="Account", email=None):
    raw = secrets.token_urlsafe(32)
    with factory() as db:
        u = User(name=name, email=email or f"{uuid4()}@example.test", onboarded=onboarded, active=active)
        db.add(u)
        db.flush()
        if platform:
            db.add(PlatformAdmin(user_id=u.id))
        db.add(Session(token_hash=main.digest(raw), user_id=u.id, expires_at=now() + timedelta(hours=8)))
        db.commit()
        return u.id, raw


def call(client, raw, method, path, body=None, csrf=True):
    headers = {"Cookie": f"{main.cfg.cookie_name}={raw}", "Origin": "http://localhost:3000"}
    if csrf:
        headers["X-CSRF-Token"] = main.csrf(raw)
    return client.request(method, path, json=body, headers=headers)


def create(client, raw, target, **extra):
    return call(
        client,
        raw,
        "POST",
        "/api/workspaces",
        {
            "name": "Bank contracts",
            "description": "Confidential project",
            "administrator_id": target,
            "request_id": str(uuid4()),
            **extra,
        },
    )


@pytest.fixture
def workspace(client, factory):
    owner, admin_token = account(factory, platform=True)
    admin, workspace_token = account(factory)
    r = create(client, admin_token, admin)
    assert r.status_code == 201
    return owner, admin_token, admin, workspace_token, r.json()["id"]


def test_bootstrap_explicit_and_idempotent(factory):
    uid, raw = account(factory)
    with factory() as db:
        assert appoint(db, uid)
        assert not appoint(db, uid)
        assert db.scalar(select(func.count()).select_from(PlatformAdmin)) == 1
        assert (
            db.scalar(select(AuditEvent).where(AuditEvent.action == "platform_admin.bootstrap")).actor_id
            is None
        )
    with pytest.raises(SystemExit):
        bootstrap(["--user-id", uid])
    with factory() as db:
        with pytest.raises(ValueError):
            appoint(db, str(uuid4()))
    uid, raw = account(factory, onboarded=False)
    with factory() as db:
        with pytest.raises(ValueError):
            appoint(db, uid)


def test_creation_is_atomic_and_admin_is_explicit(client, factory):
    owner, raw = account(factory, platform=True)
    target, other = account(factory)
    r = create(client, raw, target)
    assert r.status_code == 201
    w = r.json()
    assert w["canManage"] and not w["canEnter"]
    assert call(client, raw, "GET", f"/api/workspaces/{w['id']}/access").status_code == 403
    assert call(client, raw, "GET", "/api/me/workspaces").json()["workspaces"] == []
    assert call(client, other, "GET", f"/api/workspaces/{w['id']}/access").status_code == 200
    with factory() as db:
        members = list(db.scalars(select(Membership)))
        assert len(members) == 1 and members[0].user_id == target and members[0].role == "Workspace admin"
        event = db.scalar(select(AuditEvent).where(AuditEvent.action == "workspace.create"))
        assert event.actor_id == owner and event.details["administrator_id"] == target
    assert create(client, raw, str(uuid4())).status_code == 422
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Workspace)) == 1


def test_creation_idempotency(client, factory):
    uid, raw = account(factory, platform=True)
    nonce = str(uuid4())
    first = create(client, raw, uid, request_id=nonce)
    second = create(client, raw, uid, request_id=nonce)
    assert first.status_code == 201 and second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    assert create(client, raw, uid, request_id=nonce, name="Different payload").status_code == 409
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Workspace)) == 1
        assert db.scalar(select(func.count()).select_from(Membership)) == 1


@pytest.mark.parametrize("role", ["Viewer", "Approver", "Agent developer"])
def test_non_admin_denials(client, factory, workspace, role):
    _, _, _, _, wid = workspace
    uid, raw = account(factory)
    with factory() as db:
        db.add(Membership(workspace_id=wid, user_id=uid, role=role, status="active"))
        db.commit()
    assert call(client, raw, "GET", "/api/me/permissions").json()["canCreateWorkspace"]
    assert create(client, raw, uid).status_code == 201
    assert call(client, raw, "GET", f"/api/workspaces/{wid}").status_code == 200
    for method, path, body in [
        ("GET", f"/api/workspaces/{wid}/members", None),
        ("GET", f"/api/workspaces/{wid}/eligible-users?email=someone@example.test", None),
        ("PATCH", f"/api/workspaces/{wid}", {"name": "Hacked"}),
        ("POST", f"/api/workspaces/{wid}/members", {"user_id": uid, "role": "Workspace admin"}),
        ("GET", "/api/admin/workspaces", None),
        ("GET", "/api/admin/users?email=a@b.test", None),
    ]:
        assert call(client, raw, method, path, body).status_code == 403


def test_add_role_change_revocation_and_audit(client, factory, workspace):
    _, _, admin, token, wid = workspace
    uid, member_token = account(factory, name="Member")
    add = call(client, token, "POST", f"/api/workspaces/{wid}/members", {"user_id": uid, "role": "Approver"})
    assert add.status_code == 201
    mid = add.json()["id"]
    assert (
        call(
            client, token, "POST", f"/api/workspaces/{wid}/members", {"user_id": uid, "role": "Approver"}
        ).status_code
        == 409
    )
    assert call(client, member_token, "GET", f"/api/workspaces/{wid}/access").status_code == 200
    assert (
        call(
            client,
            token,
            "PATCH",
            f"/api/workspaces/{wid}/members/{mid}",
            {"role": "Agent developer", "status": "revoked"},
        ).status_code
        == 200
    )
    assert call(client, member_token, "GET", f"/api/workspaces/{wid}/access").status_code == 403
    assert call(client, member_token, "GET", f"/api/workspaces/{wid}").status_code == 403
    assert (
        call(client, member_token, "GET", "/api/me/workspaces").json()["workspaces"][0]["status"] == "revoked"
    )
    with factory() as db:
        event = db.scalar(
            select(AuditEvent).where(AuditEvent.action == "membership.change", AuditEvent.result == "success")
        )
        assert event.actor_id == admin and event.resource == wid
        assert event.details["before"] == {"role": "Approver", "status": "active"}
        assert event.details["after"] == {"role": "Agent developer", "status": "revoked"}


@pytest.mark.parametrize("status", ["pending", "denied", "revoked"])
def test_inactive_memberships(client, factory, workspace, status):
    _, _, _, _, wid = workspace
    uid, raw = account(factory)
    with factory() as db:
        db.add(Membership(workspace_id=wid, user_id=uid, role="Workspace admin", status=status))
        db.commit()
    assert call(client, raw, "GET", f"/api/workspaces/{wid}/access").status_code == 403
    assert call(client, raw, "GET", f"/api/workspaces/{wid}/members").status_code == 403
    assert call(client, raw, "GET", "/api/me/permissions").json()["workspaces"] == []


def test_last_admin_protection(client, factory, workspace):
    _, _, admin, token, wid = workspace
    with factory() as db:
        mid = db.scalar(select(Membership.id).where(Membership.user_id == admin))
    for role, status in [
        ("Viewer", "active"),
        ("Workspace admin", "revoked"),
        ("Workspace admin", "pending"),
    ]:
        assert (
            call(
                client,
                token,
                "PATCH",
                f"/api/workspaces/{wid}/members/{mid}",
                {"role": role, "status": status},
            ).status_code
            == 409
        )
    uid, _ = account(factory)
    assert (
        call(
            client,
            token,
            "POST",
            f"/api/workspaces/{wid}/members",
            {"user_id": uid, "role": "Workspace admin"},
        ).status_code
        == 201
    )
    assert (
        call(
            client,
            token,
            "PATCH",
            f"/api/workspaces/{wid}/members/{mid}",
            {"role": "Viewer", "status": "active"},
        ).status_code
        == 200
    )
    assert call(client, token, "GET", f"/api/workspaces/{wid}/members").status_code == 403


def test_cross_workspace_and_unknown_resource_denial(client, factory, workspace):
    owner, admin_token, admin, token, wid = workspace
    other, _ = account(factory)
    second = create(client, admin_token, other).json()["id"]
    with factory() as db:
        mid = db.scalar(select(Membership.id).where(Membership.workspace_id == second))
    assert call(client, token, "GET", f"/api/workspaces/{second}").status_code == 403
    assert call(client, token, "GET", "/api/workspaces/missing").status_code == 403
    assert (
        call(
            client,
            token,
            "PATCH",
            f"/api/workspaces/{wid}/members/{mid}",
            {"role": "Viewer", "status": "revoked"},
        ).status_code
        == 404
    )
    with factory() as db:
        assert db.get(Membership, mid).status == "active"


def test_scoped_lookup_exact_and_existing_onboarded_only(client, factory, workspace):
    _, _, _, token, wid = workspace
    uid, _ = account(factory, email="shared@example.test", name="One")
    uid2, _ = account(factory, email="shared@example.test", name="Two")
    account(factory, email="shared@example.test", onboarded=False)
    account(factory, email="shared@example.test", active=False)
    assert (
        call(client, token, "GET", f"/api/workspaces/{wid}/eligible-users?email=shared").json()["users"] == []
    )
    result = call(
        client, token, "GET", f"/api/workspaces/{wid}/eligible-users?email=shared%40example.test"
    ).json()["users"]
    assert {u["id"] for u in result} == {uid, uid2}
    assert call(client, token, "GET", "/api/admin/users?email=shared%40example.test").status_code == 403


def test_validation_csrf_and_database_constraints(client, factory, workspace):
    owner, raw, _, token, wid = workspace
    assert create(client, raw, owner, name="   ").status_code == 422
    assert create(client, raw, owner, platformAdmin=True).status_code == 422
    assert (
        call(client, token, "PATCH", f"/api/workspaces/{wid}", {"name": "No CSRF"}, csrf=False).status_code
        == 403
    )
    uid, _ = account(factory)
    assert (
        call(
            client,
            token,
            "POST",
            f"/api/workspaces/{wid}/members",
            {"user_id": uid, "role": "Platform admin"},
        ).status_code
        == 422
    )
    with factory() as db:
        db.add(Membership(workspace_id=wid, user_id=uid, role="Invented role", status="active"))
        with pytest.raises(IntegrityError):
            db.commit()


def test_metadata_updates_and_platform_management(client, factory, workspace):
    _, raw, _, token, wid = workspace
    assert (
        call(
            client,
            token,
            "PATCH",
            f"/api/workspaces/{wid}",
            {"name": "Updated", "description": "New description"},
        ).status_code
        == 200
    )
    assert call(client, token, "GET", f"/api/workspaces/{wid}").json()["name"] == "Updated"
    admin_list = call(client, raw, "GET", "/api/admin/workspaces")
    assert admin_list.status_code == 200 and admin_list.json()["workspaces"][0]["id"] == wid


def test_unauthenticated_access(client):
    for path in [
        "/api/me/permissions",
        "/api/admin/workspaces",
        "/api/workspaces/missing",
        "/api/workspaces/missing/members",
    ]:
        assert client.get(path).status_code == 401


def test_concurrent_last_admin_demotion(client, factory, workspace):
    if factory.kw["bind"].dialect.name != "postgresql":
        pytest.skip("PostgreSQL row lock test")
    _, _, admin, token, wid = workspace
    uid, other = account(factory)
    added = call(
        client, token, "POST", f"/api/workspaces/{wid}/members", {"user_id": uid, "role": "Workspace admin"}
    ).json()
    with factory() as db:
        first = db.scalar(select(Membership.id).where(Membership.user_id == admin))
    barrier = Barrier(2)

    def invoke(args):
        raw, mid = args
        with TestClient(main.app, base_url="http://localhost:3000", follow_redirects=False) as c:
            barrier.wait(timeout=5)
            return call(
                c,
                raw,
                "PATCH",
                f"/api/workspaces/{wid}/members/{mid}",
                {"role": "Viewer", "status": "active"},
            ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(invoke, [(token, first), (other, added["id"])]))
    assert sorted(results) == [200, 409]
    with factory() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(Membership)
                .where(
                    Membership.workspace_id == wid,
                    Membership.role == "Workspace admin",
                    Membership.status == "active",
                )
            )
            == 1
        )


def test_self_service_creation_has_no_global_privileges(client, factory):
    uid, raw = account(factory)
    other_id, other_raw = account(factory)
    assert call(client, raw, "GET", "/api/me/workspaces").json()["workspaces"] == []
    payload = {"name": "My legal project", "request_id": str(uuid4())}
    response = call(client, raw, "POST", "/api/workspaces", payload)
    assert response.status_code == 201
    wid = response.json()["id"]
    assert response.json()["canEnter"] and response.json()["canManage"]
    assert response.json()["role"] == "Workspace admin"
    assert call(client, raw, "GET", "/api/me/permissions").json()["platformAdmin"] is False
    assert call(client, raw, "GET", "/api/admin/workspaces").status_code == 403
    assert call(client, other_raw, "GET", f"/api/workspaces/{wid}").status_code == 403
    assert (
        call(
            client,
            raw,
            "POST",
            "/api/workspaces",
            {**payload, "request_id": str(uuid4()), "administrator_id": other_id},
        ).status_code
        == 403
    )
    assert call(client, raw, "POST", "/api/workspaces", payload).json()["id"] == wid
    assert call(client, other_raw, "POST", "/api/workspaces", payload).status_code == 409
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(PlatformAdmin)) == 0
        assert db.scalar(select(Membership.user_id).where(Membership.workspace_id == wid)) == uid


def test_unfinished_profile_cannot_create_workspace(client, factory):
    uid, raw = account(factory, onboarded=False)
    assert not call(client, raw, "GET", "/api/me/permissions").json()["canCreateWorkspace"]
    assert create(client, raw, uid).status_code == 403
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Workspace)) == 0


def test_invitations_require_acceptance_and_exact_account(client, factory, workspace):
    _, _, _, admin, wid = workspace
    path = f"/api/workspaces/{wid}/invitations"
    result = call(client, admin, "POST", path, {"email": " New.Person@example.test ", "role": "Approver"})
    assert result.status_code == 201
    iid = result.json()["id"]
    assert call(client, admin, "POST", path, {"email": "new.person@example.test"}).status_code == 409
    uid, recipient = account(factory, email="new.person@example.test")
    _, stranger = account(factory)
    assert call(client, recipient, "GET", f"/api/workspaces/{wid}/access").status_code == 403
    assert call(client, stranger, "GET", "/api/me/invitations").json() == {"invitations": []}
    assert call(client, stranger, "POST", f"/api/me/invitations/{iid}/accept").status_code == 403
    inbox = call(client, recipient, "GET", "/api/me/invitations").json()["invitations"]
    assert inbox[0]["role"] == "Approver"
    assert call(client, recipient, "POST", f"/api/me/invitations/{iid}/accept", csrf=False).status_code == 403
    assert call(client, recipient, "POST", f"/api/me/invitations/{iid}/accept").status_code == 200
    assert call(client, recipient, "POST", f"/api/me/invitations/{iid}/accept").status_code == 409
    assert call(client, recipient, "GET", f"/api/workspaces/{wid}/access").status_code == 200
    assert call(client, recipient, "GET", path).status_code == 403
    with factory() as db:
        member = db.scalar(
            select(Membership).where(Membership.user_id == uid, Membership.workspace_id == wid)
        )
        assert member.role == "Approver"
        assert (
            db.scalar(
                select(AuditEvent).where(
                    AuditEvent.action == "invitation.accept", AuditEvent.result == "success"
                )
            ).actor_id
            == uid
        )


def test_invitation_revocation_expiry_authority_and_existing_access(client, factory, workspace):
    from agentops.models import WorkspaceInvitation

    _, _, admin_id, admin, wid = workspace
    _, recipient = account(factory, email="target@example.test")
    base = f"/api/workspaces/{wid}/invitations"

    def invite():
        response = call(client, admin, "POST", base, {"email": "target@example.test", "role": "Viewer"})
        assert response.status_code == 201
        return response.json()["id"]

    iid = invite()
    assert call(client, recipient, "POST", f"{base}/{iid}/revoke").status_code == 403
    assert call(client, admin, "POST", f"{base}/{iid}/revoke").status_code == 200
    assert call(client, recipient, "POST", f"/api/me/invitations/{iid}/accept").status_code == 409
    iid = invite()
    with factory() as db:
        db.get(WorkspaceInvitation, iid).expires_at = now() - timedelta(seconds=1)
        db.commit()
    assert call(client, recipient, "GET", "/api/me/invitations").json()["invitations"] == []
    assert call(client, recipient, "POST", f"/api/me/invitations/{iid}/accept").status_code == 409
    iid = invite()
    with factory() as db:
        m = db.scalar(
            select(Membership).where(Membership.user_id == admin_id, Membership.workspace_id == wid)
        )
        m.status = "revoked"
        db.commit()
    assert call(client, recipient, "POST", f"/api/me/invitations/{iid}/accept").status_code == 409
