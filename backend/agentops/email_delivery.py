"""Resend transport and invitation rendering. No provider/session tokens enter email."""

from dataclasses import dataclass
from html import escape
from uuid import UUID

import httpx2 as httpx


@dataclass(frozen=True)
class EmailResult:
    status: str
    provider_id: str | None = None
    error_code: str | None = None


def invitation_payload(cfg, invitation, workspace):
    role = "Admin" if invitation.role == "Workspace admin" else invitation.role
    url = cfg.app_base_url + "/workspaces"
    expiry = invitation.expires_at.strftime("%d %b %Y, %H:%M UTC")
    text = (
        f"You have been invited to {workspace.name} on AgentOps as {role}.\n\n"
        f"Review invitation: {url}\n"
        f"Sign in with {invitation.email}, complete your profile and accept the invitation.\n"
        f"Expires: {expiry}. Signing in or opening this link does not grant access automatically.\n"
        "If you were not expecting this invitation, you can ignore this email."
    )
    html = f'''<!doctype html><html><body style="margin:0;background:#EDEEF5;color:#343B50;font-family:Arial,sans-serif">
<div style="max-width:560px;margin:32px auto;padding:32px;background:#F8F8FC;border:1px solid #D9DEEA;border-radius:12px">
<p style="font-size:24px;font-weight:bold;color:#192543">AgentOps</p>
<h1 style="font-size:26px;color:#192543">You're invited</h1>
<p>Join <strong>{escape(workspace.name)}</strong> as <strong>{escape(role)}</strong>.</p>
<p>Sign in with <strong>{escape(invitation.email)}</strong>, complete your profile and accept your invitation.</p>
<p style="margin:28px 0"><a href="{escape(url, quote=True)}" style="display:inline-block;background:#192543;color:#F8F8FC;padding:14px 22px;border-radius:8px;text-decoration:none">Review invitation</a></p>
<p style="font-size:13px;color:#68718A">Expires: {expiry}. Opening this link does not grant access automatically.</p>
<p style="font-size:13px;color:#68718A">If you weren't expecting this invitation, ignore this email.</p>
</div></body></html>'''
    return {
        "from": cfg.email_from,
        "to": [invitation.email],
        "subject": "You're invited to an AgentOps workspace",
        "html": html,
        "text": text,
    }


def send_email(cfg, payload, attempt_key):
    """An accepted API response is not proof of delivery; ambiguous failures keep the same key."""
    try:
        with httpx.Client(timeout=10, follow_redirects=False, trust_env=False) as client:
            response = client.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {cfg.resend_api_key}",
                    "Idempotency-Key": f"invitation/{attempt_key}",
                },
                json=payload,
            )
        if response.status_code in {200, 201}:
            provider_id = str(UUID(response.json()["id"]))
            return EmailResult("accepted", provider_id=provider_id)
        if response.status_code >= 500 or response.status_code in {408, 409, 429}:
            return EmailResult("unknown", error_code="provider_retry_required")
        return EmailResult("failed", error_code="provider_rejected")
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        # Never return provider response bodies/exceptions: they may expose email content or credentials.
        return EmailResult("unknown", error_code="provider_result_unknown")
