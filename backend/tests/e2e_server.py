"""Test-only OIDC provider HTTP harness. Never imported by agentops or production entrypoints.

Requires AGENTOPS_E2E=1 and a separate agentops_e2e PostgreSQL database.
"""

import base64
import hashlib
import os
import secrets
import time
from datetime import timedelta
from urllib.parse import urlencode

if os.environ.get("AGENTOPS_E2E") != "1":
    raise RuntimeError("This test harness requires AGENTOPS_E2E=1")

from authlib.integrations.starlette_client import OAuth
from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse
from joserfc import jwt
from joserfc.jwk import RSAKey
from sqlalchemy import select

from agentops import main
from agentops.database import factory
from agentops.models import Membership, PlatformAdmin, Session, User, Workspace, now
from agentops.bootstrap_admin import appoint

if main.cfg.app_env != "test" or not main.cfg.database_url.endswith("/agentops_e2e"):
    raise RuntimeError("Test harness requires APP_ENV=test and dedicated agentops_e2e database")

app = main.app
key = RSAKey.generate_key(2048, parameters={"kid": "e2e-key"})
codes = {}
registry = OAuth()
registry.register(
    "google",
    client_id="e2e-client",
    client_secret="e2e-test-only-secret",
    authorize_url="http://localhost:8000/test-provider/authorize",
    access_token_url="http://localhost:8000/test-provider/token",
    client_kwargs={"scope": "openid profile email", "code_challenge_method": "S256"},
    issuer="https://accounts.google.com",
    jwks={"keys": [key.as_dict(private=False)]},
    id_token_signing_alg_values_supported=["RS256"],
)
main.oauth = registry


@app.get("/test-provider/authorize")
def authorize(request: Request):
    p = request.query_params
    code = secrets.token_urlsafe(24)
    codes[code] = {"nonce": p["nonce"], "challenge": p["code_challenge"]}
    return RedirectResponse(
        main.cfg.app_base_url + "/api/auth/google/callback?" + urlencode({"code": code, "state": p["state"]}),
        303,
    )


@app.post("/test-provider/token")
async def token(request: Request):
    from urllib.parse import parse_qs

    p = parse_qs((await request.body()).decode())
    code = codes.pop(p.get("code", [""])[0], None)
    verifier = p.get("code_verifier", [""])[0]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    if not code or not secrets.compare_digest(code["challenge"], challenge):
        return JSONResponse({"error": "invalid_grant"}, 400)
    claims = {
        "sub": "e2e-browser-user",
        "iss": "https://accounts.google.com",
        "aud": "e2e-client",
        "iat": int(time.time()),
        "exp": int(time.time()) + 300,
        "nonce": code["nonce"],
        "email": "browser-test@gmail.com",
        "email_verified": True,
        "name": "Browser Test User",
    }
    return {
        "access_token": "test-only-not-persisted",
        "token_type": "Bearer",
        "id_token": jwt.encode({"alg": "RS256", "kid": "e2e-key"}, claims, key),
    }


@app.post("/test-provider/reset")
def reset():
    with factory() as db:
        for model in [
            Membership,
            Session,
            main.Identity,
            PlatformAdmin,
            Workspace,
            User,
            main.AuthTransaction,
            main.AuditEvent,
        ]:
            db.query(model).delete()
        db.commit()
    return {"ok": True}


@app.post("/test-provider/membership")
def membership():
    with factory() as db:
        user = db.scalar(select(User))
        db.add(Workspace(id="e2e-workspace", name="Engineering"))
        db.flush()
        db.add(Membership(user_id=user.id, workspace_id="e2e-workspace", role="Viewer", status="active"))
        db.commit()
    return {"ok": True}


@app.post("/test-provider/expire")
def expire():
    with factory() as db:
        for s in db.scalars(select(Session)):
            s.last_seen_at = now() - timedelta(minutes=31)
        db.commit()
    return {"ok": True}


@app.post("/test-provider/bootstrap")
def bootstrap_workspace_operator():
    with factory() as db:
        user = db.scalar(select(User).where(User.email == "browser-test@gmail.com"))
        appoint(db, user.id)
        member = User(name="Maya Chen", email="member@example.test", onboarded=True)
        db.add(member)
        db.commit()
    return {"ok": True}


@app.post("/test-provider/member-session")
def member_session():
    with factory() as db:
        user = db.scalar(select(User).where(User.email == "member@example.test"))
        raw = secrets.token_urlsafe(32)
        db.add(Session(token_hash=main.digest(raw), user_id=user.id, expires_at=now() + timedelta(hours=8)))
        db.commit()
    response = JSONResponse({"ok": True})
    main.cookie(response, main.cfg.cookie_name, raw, 28800)
    return response
