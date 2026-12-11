from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import httpx2 as httpx
import pytest
from authlib.integrations.starlette_client import OAuth
from joserfc import jwt
from joserfc.jwk import RSAKey
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from agentops import main
from agentops.cleanup import cleanup
from agentops.config import Settings
from agentops.models import AuditEvent, AuthTransaction, Identity, Membership, Session, User, Workspace, now

ORIGIN = {"Origin": "http://localhost:3000"}


@pytest.fixture
def oidc(monkeypatch):
    """Substitute only provider HTTP; exercise real Authlib state, PKCE, nonce and JWT validation."""
    key = RSAKey.generate_key(2048, parameters={"kid": "test-key"})
    state = {
        "nonce": "",
        "count": 0,
        "verifier": None,
        "info": {
            "sub": "google-subject",
            "email": "allowed@gmail.com",
            "email_verified": True,
            "iss": "https://accounts.google.com",
            "aud": "test-client",
            "name": "Test User",
        },
    }

    def transport(request):
        if request.url.path == "/token":
            state["count"] += 1
            state["verifier"] = parse_qs(request.content.decode()).get("code_verifier", [None])[0]
            claims = {
                "iat": int(now().timestamp()),
                "exp": int(now().timestamp()) + 300,
                "nonce": state["nonce"],
                **state["info"],
            }
            token = jwt.encode({"alg": "RS256", "kid": "test-key"}, claims, key)
            return httpx.Response(
                200, json={"access_token": "never-persist-this", "token_type": "Bearer", "id_token": token}
            )
        return httpx.Response(404)

    registry = OAuth()
    registry.register(
        "google",
        client_id="test-client",
        client_secret="test-secret",
        authorize_url="https://accounts.google.com/authorize",
        access_token_url="https://accounts.google.com/token",
        client_kwargs={
            "scope": "openid profile email",
            "code_challenge_method": "S256",
            "transport": httpx.MockTransport(transport),
        },
        issuer="https://accounts.google.com",
        jwks={"keys": [key.as_dict(private=False)]},
        id_token_signing_alg_values_supported=["RS256"],
    )
    monkeypatch.setattr(main, "oauth", registry)
    return state


def begin(client, oidc):
    response = client.post("/api/auth/google/login", headers=ORIGIN)
    assert response.status_code == 302
    params = parse_qs(urlparse(response.headers["location"]).query)
    oidc["nonce"] = params["nonce"][0]
    assert params["scope"] == ["openid profile email"]
    assert params["code_challenge_method"] == ["S256"]
    return params["state"][0]


def login(client, oidc):
    return client.get(
        "/api/auth/google/callback", params={"state": begin(client, oidc), "code": "one-use-code"}
    )


def headers(client):
    r = client.get("/api/auth/session")
    assert r.status_code == 200
    return {**ORIGIN, "X-CSRF-Token": r.json()["csrfToken"]}


def test_registration_returning_user_and_audit(client, oidc, factory):
    r = login(client, oidc)
    assert r.headers["location"] == "/onboarding"
    assert len(oidc["verifier"]) >= 43
    assert "HttpOnly" in r.headers["set-cookie"] and "SameSite=lax" in r.headers["set-cookie"]
    first = client.get("/api/auth/session").json()["user"]["id"]
    assert client.get("/api/me/workspaces").status_code == 403
    assert (
        client.patch("/api/me/profile", json={"name": "Test User"}, headers=headers(client)).status_code
        == 200
    )
    assert client.get("/api/me/workspaces").json() == {"workspaces": []}
    assert login(client, oidc).headers["location"] == "/workspaces"
    assert client.get("/api/auth/session").json()["user"]["id"] == first
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 1
        assert db.scalar(select(func.count()).select_from(Membership)) == 0
        assert db.scalar(select(func.count()).select_from(Session)) == 1
        assert all(t.data == {} for t in db.scalars(select(AuthTransaction)))
        assert {e.action for e in db.scalars(select(AuditEvent))} >= {
            "auth.registered",
            "auth.login",
            "auth.profile_completed",
        }


@pytest.mark.parametrize("mutation", ["nonce", "aud", "iss", "expired"])
def test_invalid_token(client, oidc, factory, mutation):
    state = begin(client, oidc)
    if mutation == "nonce":
        oidc["nonce"] = "attacker"
    elif mutation == "expired":
        oidc["info"]["exp"] = int(now().timestamp()) - 600
    else:
        oidc["info"][mutation] = "attacker"
    r = client.get("/api/auth/google/callback", params={"state": state, "code": "code"})
    assert r.headers["location"].startswith("/signin?error=")
    assert client.get("/api/auth/session").status_code == 401
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 0


@pytest.mark.parametrize("valid", [True, False])
def test_single_use_transaction(client, oidc, valid):
    state = begin(client, oidc)
    raw = client.cookies.get(main.cfg.transaction_cookie)
    response = client.get(
        "/api/auth/google/callback", params={"state": state if valid else "tampered", "code": "code"}
    )
    assert response.headers["location"] == ("/onboarding" if valid else "/signin?error=failed")
    client.cookies.set(main.cfg.transaction_cookie, raw, domain="localhost.local", path="/")
    assert (
        client.get("/api/auth/google/callback", params={"state": state, "code": "code"}).headers["location"]
        == "/signin?error=failed"
    )
    assert oidc["count"] == int(valid)


@pytest.mark.parametrize("email,verified", [("other@gmail.com", True), ("allowed@gmail.com", False)])
def test_allowlisting(client, oidc, factory, email, verified):
    oidc["info"].update(email=email, email_verified=verified)
    assert login(client, oidc).headers["location"] == (
        "/access-denied" if verified else "/signin?error=failed"
    )
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 0


def test_csrf_rotation_logout(client, oidc):
    login(client, oidc)
    old = client.cookies.get(main.cfg.cookie_name)
    assert client.post("/api/auth/session/rotate", headers=ORIGIN).status_code == 403
    h = headers(client)
    assert (
        client.post("/api/auth/session/rotate", headers={**h, "Origin": "https://evil.example"}).status_code
        == 403
    )
    assert client.post("/api/auth/session/rotate", headers=h).status_code == 200
    new = client.cookies.get(main.cfg.cookie_name)
    assert old != new
    assert (
        client.get("/api/auth/session", headers={"Cookie": f"{main.cfg.cookie_name}={old}"}).status_code
        == 401
    )
    assert client.post("/api/auth/logout", headers=headers(client)).status_code == 200
    assert (
        client.get("/api/auth/session", headers={"Cookie": f"{main.cfg.cookie_name}={new}"}).status_code
        == 401
    )


@pytest.mark.parametrize("kind", ["idle", "absolute"])
def test_expiry(client, oidc, factory, kind):
    login(client, oidc)
    with factory() as db:
        s = db.scalar(select(Session))
        if kind == "idle":
            s.last_seen_at = now() - timedelta(minutes=31)
        else:
            s.expires_at = now() - timedelta(seconds=1)
        db.commit()
    assert client.get("/api/auth/session").status_code == 401
    with factory() as db:
        assert db.scalar(select(AuditEvent).where(AuditEvent.action == "auth.session_expired"))


def test_rotation_and_polling_preserve_deadlines(client, oidc, factory):
    login(client, oidc)
    with factory() as db:
        s = db.scalar(select(Session))
        s.last_seen_at = now() - timedelta(minutes=20)
        before, end = s.last_seen_at, s.expires_at
        db.commit()
    client.get("/api/auth/session")
    client.post("/api/auth/session/rotate", headers=headers(client))
    with factory() as db:
        s = db.scalar(select(Session))
        assert main.aware(s.last_seen_at) == main.aware(before)
        assert main.aware(s.expires_at) == main.aware(end)


def test_workspace_membership(client, oidc, factory):
    login(client, oidc)
    client.patch("/api/me/profile", json={"name": "Name"}, headers=headers(client))
    with factory() as db:
        user = db.scalar(select(User))
        for wid, status in [("active", "active"), ("pending", "pending"), ("denied", "denied")]:
            db.add(Workspace(id=wid, name=wid))
            db.flush()
            db.add(Membership(user_id=user.id, workspace_id=wid, role="Viewer", status=status))
        db.add(Workspace(id="other", name="Private"))
        db.commit()
    assert len(client.get("/api/me/workspaces").json()["workspaces"]) == 3
    assert client.get("/api/workspaces/active/access").status_code == 200
    for wid in ["pending", "denied", "other", "nonexistent"]:
        assert client.get(f"/api/workspaces/{wid}/access").status_code == 403


def test_disabled_account(client, oidc, factory):
    login(client, oidc)
    with factory() as db:
        db.scalar(select(User)).active = False
        db.commit()
    assert client.get("/api/auth/session").status_code == 401
    assert login(client, oidc).headers["location"] == "/access-denied"


def test_expired_transaction_cleanup(client, oidc, factory):
    state = begin(client, oidc)
    with factory() as db:
        db.scalar(select(AuthTransaction)).expires_at = now() - timedelta(seconds=1)
        db.commit()
    assert (
        client.get("/api/auth/google/callback", params={"state": state, "code": "code"}).headers["location"]
        == "/signin?error=failed"
    )
    login(client, oidc)
    with factory() as db:
        db.scalar(select(Session)).last_seen_at = now() - timedelta(hours=1)
        db.commit()
        assert cleanup(db)["sessions"] == 1
        assert db.scalar(select(func.count()).select_from(AuditEvent)) > 0


def test_identity_unique_and_no_email_link(client, oidc, factory):
    login(client, oidc)
    oidc["info"]["sub"] = "different-identity"
    login(client, oidc)
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 2
        i = db.scalar(select(Identity))
        db.add(Identity(provider=i.provider, issuer=i.issuer, subject=i.subject, user_id=i.user_id))
        with pytest.raises(IntegrityError):
            db.commit()


def test_missing_configuration_and_auth(client):
    for path in ["/api/auth/session", "/api/me/workspaces", "/api/workspaces/anything/access"]:
        assert client.get(path).status_code == 401
    assert (
        client.post("/api/auth/google/login", headers=ORIGIN).headers["location"]
        == "/signin?error=unavailable"
    )
    assert client.get("/api/auth/providers").json() == {"microsoft": False, "google": False}
    assert client.post("/api/auth/google/login").headers["location"] == "/signin?error=failed"


def test_production_settings():
    with pytest.raises(ValueError):
        Settings(
            database_url="postgresql+psycopg://test:test@localhost/test",
            app_env="production",
            app_base_url="http://example.com",
            dev_allowed_emails="",
        )
    with pytest.raises(ValueError):
        Settings(
            app_env="production", app_base_url="https://example.com", dev_allowed_emails="allowed@gmail.com"
        )
    c = Settings(
        database_url="postgresql+psycopg://test:test@localhost/test",
        app_env="production",
        app_base_url="https://example.com",
        dev_allowed_emails="",
    )
    assert c.secure and c.cookie_name.startswith("__Host-")


def test_security_headers_and_redirect(client, oidc):
    response = client.get("/api/auth/providers")
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["referrer-policy"] == "no-referrer"
    state = begin(client, oidc)
    assert (
        client.get(
            "/api/auth/google/callback",
            params={"state": state, "code": "code", "next": "https://evil.example"},
        ).headers["location"]
        == "/onboarding"
    )


def test_microsoft_tenant_validation(client, oidc, monkeypatch):
    tenant = "11111111-1111-1111-1111-111111111111"
    issuer = f"https://login.microsoftonline.com/{tenant}/v2.0"
    monkeypatch.setattr(main, "cfg", main.cfg.model_copy(update={"microsoft_tenant_id": tenant}))
    # Reuse the test provider's signer/transport but exercise the Microsoft application branch.
    google = main.oauth.create_client("google")
    main.oauth._clients["microsoft"] = google
    google.name = "microsoft"
    google.framework.name = "microsoft"
    google.server_metadata["issuer"] = issuer
    oidc["info"].update(iss=issuer, tid=tenant, sub="microsoft-subject")
    response = client.post("/api/auth/microsoft/login", headers=ORIGIN)
    p = parse_qs(urlparse(response.headers["location"]).query)
    oidc["nonce"] = p["nonce"][0]
    assert (
        client.get("/api/auth/microsoft/callback", params={"state": p["state"][0], "code": "code"}).headers[
            "location"
        ]
        == "/onboarding"
    )
    oidc["info"]["tid"] = "another-tenant"
    response = client.post("/api/auth/microsoft/login", headers=ORIGIN)
    p = parse_qs(urlparse(response.headers["location"]).query)
    oidc["nonce"] = p["nonce"][0]
    assert (
        client.get("/api/auth/microsoft/callback", params={"state": p["state"][0], "code": "code"}).headers[
            "location"
        ]
        == "/signin?error=failed"
    )


def test_rotation_login_revokes_previous_cookie(client, oidc):
    login(client, oidc)
    old = client.cookies.get(main.cfg.cookie_name)
    login(client, oidc)
    assert client.cookies.get(main.cfg.cookie_name) != old
    assert (
        client.get("/api/auth/session", headers={"Cookie": f"{main.cfg.cookie_name}={old}"}).status_code
        == 401
    )


def test_activity_updates_idle_not_absolute(client, oidc, factory):
    login(client, oidc)
    with factory() as db:
        s = db.scalar(select(Session))
        s.last_seen_at = now() - timedelta(minutes=20)
        before, absolute = s.last_seen_at, s.expires_at
        db.commit()
    assert client.post("/api/auth/session/activity", headers=headers(client)).status_code == 200
    with factory() as db:
        s = db.scalar(select(Session))
        assert main.aware(s.last_seen_at) > main.aware(before)
        assert main.aware(s.expires_at) == main.aware(absolute)


def test_explicit_production_google_domain(client, oidc, monkeypatch):
    monkeypatch.setattr(
        main,
        "cfg",
        main.cfg.model_copy(
            update={
                "app_env": "production",
                "dev_allowed_emails": "",
                "google_workspace_domains": "company.example",
            }
        ),
    )
    assert login(client, oidc).headers["location"] == "/signin?error=failed"
    oidc["info"]["hd"] = "company.example"
    assert login(client, oidc).headers["location"] == "/onboarding"


def test_membership_database_uniqueness(client, oidc, factory):
    login(client, oidc)
    with factory() as db:
        user = db.scalar(select(User))
        db.add(Workspace(id="unique", name="Unique"))
        db.flush()
        db.add(Membership(user_id=user.id, workspace_id="unique", role="Viewer"))
        db.commit()
        db.add(Membership(user_id=user.id, workspace_id="unique", role="Workspace admin"))
        with pytest.raises(IntegrityError):
            db.commit()


def test_bad_signature(client, oidc):
    state = begin(client, oidc)
    google = main.oauth.create_client("google")
    wrong = RSAKey.generate_key(2048, parameters={"kid": "test-key"})
    google.server_metadata["jwks"] = {"keys": [wrong.as_dict(private=False)]}
    assert (
        client.get("/api/auth/google/callback", params={"state": state, "code": "code"}).headers["location"]
        == "/signin?error=failed"
    )
    assert client.get("/api/auth/session").status_code == 401


def test_cancellation_and_missing_browser_binding(client, oidc):
    state = begin(client, oidc)
    assert (
        client.get("/api/auth/google/callback", params={"state": state, "error": "access_denied"}).headers[
            "location"
        ]
        == "/signin?error=failed"
    )
    state = begin(client, oidc)
    client.cookies.clear()
    assert (
        client.get("/api/auth/google/callback", params={"state": state, "code": "code"}).headers["location"]
        == "/signin?error=failed"
    )
    assert oidc["count"] == 0


def test_concurrent_callback_consumed_once(client, oidc, factory):
    if factory.kw["bind"].dialect.name != "postgresql":
        pytest.skip("Row-lock concurrency requires PostgreSQL")
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from fastapi.testclient import TestClient

    state = begin(client, oidc)
    raw = client.cookies.get(main.cfg.transaction_cookie)
    barrier = Barrier(2)

    def invoke():
        with TestClient(main.app, base_url="http://localhost:3000", follow_redirects=False) as other:
            barrier.wait(timeout=5)
            return other.get(
                "/api/auth/google/callback",
                params={"state": state, "code": "code"},
                headers={"Cookie": f"{main.cfg.transaction_cookie}={raw}"},
            ).headers["location"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: invoke(), range(2)))
    assert sorted(results) == ["/onboarding", "/signin?error=failed"]
    assert oidc["count"] == 1
