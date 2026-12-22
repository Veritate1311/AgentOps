"""Authentication boundary. All provider exchanges happen server-side."""

import hashlib
import hmac
import secrets
from datetime import timedelta, timezone
from uuid import uuid4

from authlib.integrations.base_client.errors import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from joserfc.errors import JoseError
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DBSession

from .config import settings
from .database import get_db
from .models import AuditEvent, AuthTransaction, Identity, Membership, Session, User, Workspace, now

from .workspaces import workspace_router
from .workspace_activity import activity_router
from .agents import agent_router
from .model_connections import model_router
from .playground import playground_router
from .observability import observability_router
from .governance import governance_router
from .agent_knowledge import agent_knowledge_router
from .knowledge import knowledge_router
from .tools_catalog import tool_router

cfg = settings()
app = FastAPI(title="AgentOps", docs_url=None, redoc_url=None, openapi_url=None)
oauth = OAuth()
for provider, client_id, secret, metadata in [
    (
        "microsoft",
        cfg.microsoft_client_id,
        cfg.microsoft_client_secret,
        f"https://login.microsoftonline.com/{cfg.microsoft_tenant_id}/v2.0/.well-known/openid-configuration",
    ),
    (
        "google",
        cfg.google_client_id,
        cfg.google_client_secret,
        "https://accounts.google.com/.well-known/openid-configuration",
    ),
]:
    if client_id and secret:
        oauth.register(
            provider,
            client_id=client_id,
            client_secret=secret,
            server_metadata_url=metadata,
            client_kwargs={"scope": "openid profile email", "code_challenge_method": "S256"},
        )


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def aware(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def audit(
    db, request, action, result, actor=None, resource="authentication", details=None, workspace_id=None
):
    from uuid import UUID

    try:
        workspace_id = str(UUID(str(workspace_id))) if workspace_id else None
    except ValueError:
        workspace_id = None
    db.add(
        AuditEvent(
            workspace_id=workspace_id,
            actor_id=actor,
            action=action,
            result=result,
            resource=resource,
            correlation_id=request.state.correlation_id,
            details=details,
        )
    )


def cookie(response, name, value, age):
    response.set_cookie(name, value, max_age=age, httponly=True, secure=cfg.secure, samesite="lax", path="/")


def clear_cookie(response, name):
    response.delete_cookie(name, path="/", httponly=True, secure=cfg.secure, samesite="lax")


def csrf(token):
    return hmac.new(cfg.session_secret.encode(), ("csrf:" + token).encode(), hashlib.sha256).hexdigest()


def check_origin(request):
    if request.headers.get("origin") != cfg.app_base_url:
        raise HTTPException(403, "Request origin not allowed")


def provider_client(provider):
    if provider not in {"microsoft", "google"}:
        raise HTTPException(404, "Unknown identity provider")
    client = oauth.create_client(provider)
    if client is None:
        raise HTTPException(503, "Identity provider is not configured")
    return client


@app.middleware("http")
async def security_headers(request, call_next):
    request.state.correlation_id = str(uuid4())
    response = await call_next(request)
    response.headers["Cache-Control"] = (
        "no-store, no-transform"
        if response.headers.get("content-type", "").startswith("text/event-stream")
        else "no-store"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Request-ID"] = request.state.correlation_id
    return response


@app.exception_handler(HTTPException)
async def http_error(request, error):
    # Browser provider handoff should end in a friendly UI, never raw exception output.
    if request.url.path.endswith(("/login", "/callback")):
        return RedirectResponse(
            "/signin?error=unavailable" if error.status_code == 503 else "/signin?error=failed", 303
        )
    response = JSONResponse({"detail": error.detail}, status_code=error.status_code)
    # Do not clear on a stale request: it may race a successful rotation in another tab.
    # Logout explicitly clears the cookie; a new login replaces it.
    return response


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/auth/providers")
def providers():
    return {
        "microsoft": bool(cfg.microsoft_client_id and cfg.microsoft_client_secret),
        "google": bool(cfg.google_client_id and cfg.google_client_secret),
    }


@app.post("/api/auth/{provider}/login")
async def login(provider: str, request: Request, db: DBSession = Depends(get_db)):
    try:
        check_origin(request)
        client = provider_client(provider)
    except HTTPException:
        audit(db, request, "auth.login", "denied_or_unconfigured")
        db.commit()
        raise
    request.scope["session"] = {}
    try:
        response = await client.authorize_redirect(
            request, cfg.app_base_url + f"/api/auth/{provider}/callback"
        )
    except Exception:
        audit(db, request, "auth.login", "provider_unavailable")
        db.commit()
        return RedirectResponse("/signin?error=unavailable", 303)
    token = secrets.token_urlsafe(32)
    # A browser has at most one pending login; restarting invalidates its old transaction.
    prior = request.cookies.get(cfg.transaction_cookie)
    if prior:
        old = db.get(AuthTransaction, digest(prior))
        if old:
            db.delete(old)
    db.add(
        AuthTransaction(
            token_hash=digest(token),
            provider=provider,
            data=request.scope["session"],
            expires_at=now() + timedelta(minutes=10),
        )
    )
    audit(db, request, "auth.login_started", "pending")
    db.commit()
    cookie(response, cfg.transaction_cookie, token, 600)
    return response


@app.get("/api/auth/{provider}/callback")
async def callback(provider: str, request: Request, db: DBSession = Depends(get_db)):
    client = provider_client(provider)
    transaction_token = request.cookies.get(cfg.transaction_cookie, "")
    transaction = db.scalar(
        select(AuthTransaction)
        .where(AuthTransaction.token_hash == digest(transaction_token))
        .with_for_update()
    )
    failure = "/signin?error=failed"
    if (
        not transaction
        or transaction.consumed
        or transaction.provider != provider
        or aware(transaction.expires_at) <= now()
    ):
        audit(db, request, "auth.callback", "invalid_transaction")
        db.commit()
        response = RedirectResponse(failure, 303)
        clear_cookie(response, cfg.transaction_cookie)
        return response
    data = dict(transaction.data)
    transaction.consumed = True
    transaction.data = {}  # Erase nonce and PKCE verifier after taking the single-use copy.
    db.commit()  # Consume before any external request; concurrent/replayed callbacks cannot exchange again.
    request.scope["session"] = data
    try:
        tokens = await client.authorize_access_token(request)
        claims = tokens["userinfo"]  # Authlib verifies signature, issuer, audience, expiry and nonce.
        subject, issuer = claims["sub"], claims["iss"]
        if not subject or not issuer:
            raise ValueError("Missing identity")
        if provider == "microsoft" and (
            claims.get("tid") != cfg.microsoft_tenant_id
            or issuer != f"https://login.microsoftonline.com/{cfg.microsoft_tenant_id}/v2.0"
        ):
            raise ValueError("Wrong tenant")
        if provider == "google" and issuer not in {"https://accounts.google.com", "accounts.google.com"}:
            raise ValueError("Wrong issuer")
        if provider == "google" and claims.get("email_verified") is not True:
            raise ValueError("Unverified Google identity email")
        if provider == "google" and cfg.app_env == "production":
            domains = {d.strip().lower() for d in cfg.google_workspace_domains.split(",") if d.strip()}
            if str(claims.get("hd", "")).lower() not in domains:
                raise ValueError("Google Workspace organization not allowed")
        email = (
            (
                claims.get("email")
                or (claims.get("preferred_username") if provider == "microsoft" else "")
                or ""
            )
            .strip()
            .lower()
        )
        if cfg.app_env != "production":
            allowed = {e.strip().lower() for e in cfg.dev_allowed_emails.split(",") if e.strip()}
            if email not in allowed or (provider == "google" and claims.get("email_verified") is not True):
                audit(db, request, "auth.login", "not_allowlisted")
                db.commit()
                response = RedirectResponse("/access-denied", 303)
                clear_cookie(response, cfg.transaction_cookie)
                return response
        identity = db.scalar(
            select(Identity).where(
                Identity.provider == provider, Identity.issuer == issuer, Identity.subject == subject
            )
        )
        if identity:
            user = db.get(User, identity.user_id)
        else:
            user = User(email=email or None, name=str(claims.get("name", ""))[:100])
            db.add(user)
            db.flush()
            db.add(Identity(provider=provider, issuer=issuer, subject=subject, user_id=user.id))
            db.flush()
            audit(db, request, "auth.registered", "success", user.id)
        if not user.active:
            audit(db, request, "auth.login", "account_disabled", user.id)
            db.commit()
            response = RedirectResponse("/access-denied", 303)
        else:
            prior = request.cookies.get(cfg.cookie_name)
            if prior:
                old = db.get(Session, digest(prior))
                if old:
                    db.delete(old)
            raw = secrets.token_urlsafe(32)
            db.add(Session(token_hash=digest(raw), user_id=user.id, expires_at=now() + timedelta(hours=8)))
            audit(db, request, "auth.login", "success", user.id)
            db.commit()
            response = RedirectResponse("/workspaces" if user.onboarded else "/onboarding", 303)
            cookie(response, cfg.cookie_name, raw, 28800)
        # No access/refresh/ID tokens persist; this feature never calls downstream provider APIs.
        del tokens
    except IntegrityError:
        db.rollback()
        audit(db, request, "auth.login", "registration_conflict")
        db.commit()
        response = RedirectResponse("/signin?error=retry", 303)
    except (OAuthError, JoseError, ValueError, KeyError, TypeError):
        db.rollback()
        audit(db, request, "auth.login", "validation_failed")
        db.commit()
        response = RedirectResponse(failure, 303)
    except Exception:
        db.rollback()
        audit(db, request, "auth.login", "provider_unavailable")
        db.commit()
        response = RedirectResponse("/signin?error=unavailable", 303)
    clear_cookie(response, cfg.transaction_cookie)
    return response


def authenticated(request: Request, db: DBSession = Depends(get_db)):
    raw = request.cookies.get(cfg.cookie_name, "")
    session = db.scalar(select(Session).where(Session.token_hash == digest(raw)).with_for_update())
    if not session:
        raise HTTPException(401, "Sign in required")
    if aware(session.expires_at) <= now() or aware(session.last_seen_at) + timedelta(minutes=30) <= now():
        audit(db, request, "auth.session_expired", "expired", session.user_id)
        db.delete(session)
        db.commit()
        raise HTTPException(401, "Session expired")
    user = db.get(User, session.user_id)
    if not user or not user.active:
        db.delete(session)
        audit(db, request, "auth.session", "account_disabled", session.user_id)
        db.commit()
        raise HTTPException(401, "Account unavailable")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        try:
            check_origin(request)
        except HTTPException:
            audit(db, request, "auth.origin", "denied", user.id)
            db.commit()
            raise
        supplied_csrf = request.headers.get("x-csrf-token", "")
        if not supplied_csrf.isascii() or not hmac.compare_digest(supplied_csrf, csrf(raw)):
            audit(db, request, "auth.csrf", "denied", user.id)
            db.commit()
            raise HTTPException(403, "Invalid request token")
    # Background session checks and rotation must not defeat the inactivity timeout.
    if request.url.path not in {"/api/auth/session", "/api/auth/session/rotate"}:
        session.last_seen_at = now()
    request.state.auth_session = session
    request.state.raw_session = raw
    return user


@app.get("/api/auth/session")
def current_session(request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)):
    db.commit()
    return {
        "user": {"id": user.id, "name": user.name, "email": user.email, "onboarded": user.onboarded},
        "csrfToken": csrf(request.state.raw_session),
        "expiresAt": request.state.auth_session.expires_at,
    }


@app.post("/api/auth/session/rotate")
def rotate(request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)):
    session = request.state.auth_session
    raw = secrets.token_urlsafe(32)
    session.token_hash = digest(raw)
    audit(db, request, "auth.session_rotated", "success", user.id)
    db.commit()
    response = JSONResponse({"csrfToken": csrf(raw)})
    cookie(response, cfg.cookie_name, raw, max(0, int((aware(session.expires_at) - now()).total_seconds())))
    return response


@app.post("/api/auth/session/activity")
def activity(request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)):
    # Called by the browser only after actual interaction, never by idle polling.
    db.commit()
    return {"ok": True}


@app.post("/api/auth/logout")
def logout(request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)):
    db.delete(request.state.auth_session)
    audit(db, request, "auth.logout", "success", user.id)
    db.commit()
    response = JSONResponse({"ok": True})
    clear_cookie(response, cfg.cookie_name)
    clear_cookie(response, cfg.transaction_cookie)
    return response


class Profile(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    job_title: str = Field(default="", max_length=100)


@app.patch("/api/me/profile")
def profile(body: Profile, request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)):
    if not body.name.strip():
        raise HTTPException(422, "Name is required")
    user.name = body.name.strip()
    user.job_title = body.job_title.strip()
    user.onboarded = True
    audit(db, request, "auth.profile_completed", "success", user.id)
    db.commit()
    return {"ok": True}


@app.get("/api/me/workspaces")
def workspaces(user=Depends(authenticated), db: DBSession = Depends(get_db)):
    if not user.onboarded:
        raise HTTPException(403, "Complete your profile first")
    rows = db.execute(
        select(Workspace, Membership).join(Membership).where(Membership.user_id == user.id)
    ).all()
    db.commit()
    return {"workspaces": [{"id": w.id, "name": w.name, "role": m.role, "status": m.status} for w, m in rows]}


@app.get("/api/workspaces/{workspace_id}/access")
def workspace_access(
    workspace_id: str, request: Request, user=Depends(authenticated), db: DBSession = Depends(get_db)
):
    member = db.scalar(
        select(Membership).where(
            Membership.user_id == user.id,
            Membership.workspace_id == workspace_id,
            Membership.status == "active",
        )
    )
    if not user.onboarded or not member:
        audit(
            db,
            request,
            "auth.workspace_access",
            "denied",
            user.id,
            "workspace_access",
            workspace_id=workspace_id,
        )
        db.commit()
        raise HTTPException(403, "Workspace access denied")
    audit(db, request, "auth.workspace_access", "success", user.id, workspace_id, workspace_id=workspace_id)
    db.commit()
    return {"workspaceId": workspace_id, "role": member.role}


# Compose feature routers using the existing authentication boundary.

app.include_router(workspace_router(authenticated, audit))
app.include_router(activity_router(authenticated, audit))
app.include_router(agent_router(authenticated, audit))

app.include_router(model_router(authenticated, audit))

app.include_router(playground_router(authenticated, audit))

app.include_router(observability_router(authenticated, audit))

app.include_router(tool_router(authenticated, audit))

app.include_router(knowledge_router(authenticated, audit))

app.include_router(agent_knowledge_router(authenticated, audit))

app.include_router(governance_router(authenticated, audit))
