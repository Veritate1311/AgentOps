"""Test-only OIDC provider HTTP harness. Never imported by agentops or production entrypoints.

Requires AGENTOPS_E2E=1 and a separate agentops_e2e PostgreSQL database.
"""

import asyncio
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

from pydantic import SecretStr
from agentops import main, workspaces, email_delivery, native_runtime
from agentops.database import factory
from agentops.models import (
    ModelConnection,
    Tool,
    ToolVersion,
    ToolGrant,
    ToolTest,
    PlaygroundSession,
    PlaygroundRun,
    Agent,
    AgentVersion,
    Membership,
    PlatformAdmin,
    Session,
    User,
    Workspace,
    WorkspaceInvitation,
    now,
)
from agentops.bootstrap_admin import appoint

if main.cfg.app_env != "test" or not main.cfg.database_url.endswith("/agentops_e2e"):
    raise RuntimeError("Test harness requires APP_ENV=test and dedicated agentops_e2e database")

if main.cfg.email_delivery_mode != "disabled":
    raise RuntimeError("Browser harness must not enable live email delivery")

email_test_state = {"mode": "disabled", "result": "accepted"}


def email_test_settings():
    return main.cfg.model_copy(
        update={
            "email_delivery_mode": email_test_state["mode"],
            "resend_api_key": "test-only-not-a-real-key",
            "email_from": "AgentOps <onboarding@resend.dev>",
            "resend_test_recipient": "member@example.test",
        }
    )


def email_test_send(*args):
    result = email_test_state["result"]
    return email_delivery.EmailResult(
        result,
        provider_id="60105d84-a743-4cc4-aa73-6530430ed1fa" if result == "accepted" else None,
        error_code="provider_rejected" if result == "failed" else None,
    )


# Test process only: production never imports this guarded module.
workspaces.settings = email_test_settings
email_delivery.send_email = email_test_send

app = main.app


@app.post("/test-provider/email")
async def configure_test_email(request: Request):
    body = await request.json()
    if body.get("result") not in {"accepted", "failed"}:
        return JSONResponse({"detail": "Invalid test scenario"}, status_code=422)
    email_test_state.update(mode="resend_test", result=body["result"])
    return {"ok": True}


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
    main.cfg.playground_enabled = False
    main.cfg.model_credential_bindings = {}
    email_test_state.update(mode="disabled", result="accepted")
    with factory() as db:
        for model in [
            ToolTest,
            ToolGrant,
            ToolVersion,
            Tool,
            PlaygroundRun,
            PlaygroundSession,
            AgentVersion,
            Agent,
            ModelConnection,
            WorkspaceInvitation,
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


@app.post("/test-provider/register-colleague")
def register_colleague():
    with factory() as db:
        db.add(User(name="Maya Chen", email="member@example.test", onboarded=True))
        db.commit()
    return {"ok": True}


# Offline provider for browser tests only. The production entrypoint never imports this file.

playground_test_state = {"mode": "success"}


async def test_model_stream(connection, messages, configuration):
    mode = playground_test_state["mode"]
    if mode == "error":
        raise RuntimeError("TEST PRIVATE PROVIDER ERROR")
    yield {"delta": "I reviewed the supplied "}
    if mode == "slow":
        await asyncio.sleep(10)
    yield {"delta": "contract evidence. Confirm the governing law and cite the relevant clauses."}
    yield {"usage": {"inputTokens": 42, "outputTokens": 21, "totalTokens": 63}}


native_runtime.azure_stream = test_model_stream


@app.post("/test-provider/playground-mode")
async def playground_mode(request: Request):
    body = await request.json()
    main.cfg.playground_enabled = body.get("mode") != "disabled"
    playground_test_state["mode"] = body.get("mode", "success")
    main.cfg.model_credential_bindings = {
        body["workspaceId"]: {"browser-model": SecretStr("test-only-not-a-real-key")}
    }
    return {"ok": True}
