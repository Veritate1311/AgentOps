# Invitation email delivery — Resend

The owner requested Resend integration now, with sender-domain setup deferred. No domain purchase, paid plan, external account change or actual email send is performed by the implementation or its automated tests.

## Enable local test sending without a domain

1. Sign in to [Resend](https://resend.com/api-keys). Create an API key named `AgentOps local`, using **Sending access**. Without a verified domain, leave the optional domain restriction unset. Store the key securely; it is shown only once. Do not paste it into chat or commit it.
2. Edit the existing root `.env` privately. Add these entries, replacing the placeholders:

```dotenv
EMAIL_DELIVERY_MODE=resend_test
RESEND_API_KEY=your-private-api-key
EMAIL_FROM="AgentOps <onboarding@resend.dev>"
RESEND_TEST_RECIPIENT=the-email-you-used-for-your-resend-account
```

3. Restart FastAPI. Apply migrations if needed, from `backend/`: `../.venv/bin/alembic upgrade head`.
4. Create a workspace invitation addressed to exactly `RESEND_TEST_RECIPIENT`, or use **Send email** on an existing pending invitation. To avoid inviting the workspace's existing admin, create the workspace with a different allowed account when testing invitation delivery to your own Resend email.
5. Check the result in **Members & roles**, Resend's email dashboard, and the recipient inbox. The application says **Accepted by Resend** only when the provider returns an email ID; this is not confirmation of inbox delivery.

Resend's `resend.dev` sender only sends to the email associated with your Resend account. The backend enforces the configured exact test recipient before any provider call. It never redirects another person's invitation to your email. Other recipients still receive in-app invitations, with a clear email restriction message. The test setting must match your actual Resend account email; Resend also independently enforces its restriction.

Creating an invitation for an address that already has a membership returns a conflict; change the existing membership instead. An invitation never bypasses Google OAuth test-user restrictions or AgentOps `DEV_ALLOWED_EMAILS`.

## When you have a domain

Verify your sending domain and its DNS records in Resend, then set:

```dotenv
EMAIL_DELIVERY_MODE=resend
EMAIL_FROM="AgentOps <invitations@mail.yourdomain.com>"
RESEND_TEST_RECIPIENT=
```

Use a sending-only API key restricted to the verified domain where possible. `APP_BASE_URL` must be the actual application origin so email links reach the correct host. Hosted production already requires HTTPS. `resend_test` is rejected in production, and normal `resend` mode rejects the shared `resend.dev` sender. No domain-verification claim is inferred from configuration; verify it with Resend before enabling delivery.

To leave outbound sending disabled while retaining in-app invitations, set `EMAIL_DELIVERY_MODE=disabled` (the default). Missing credentials in an enabled mode fail startup with a configuration error; the app does not silently pretend email delivery is enabled.

## User journey and API

An admin chooses email and role → invitation persists → email is attempted when allowed → recipient selects **Review invitation** → signs in and completes their profile if necessary → reviews their invitations in Workspaces → explicitly accepts → backend validates membership boundaries and grants the selected scoped role.

The review link points to the configured application's `/workspaces` page, not a bearer-token acceptance endpoint. Email forwarding and automated link scanners cannot grant access. The matching signed-in account and a valid pending invitation are still required. Emails include workspace name, role and expiry, with escaped HTML and a plain-text alternative. No provider/session credentials are emailed.

`POST /api/workspaces/{workspace_id}/invitations/{invitation_id}/send-email` sends or resends a pending, unexpired invitation. It requires current workspace administration, the authenticated session, exact Origin and CSRF token. It neither extends invitation expiry nor changes role or membership. Creation automatically attempts an eligible email after persisting the invitation. Email failure does not discard that invitation.

Invitation responses expose safe `emailStatus`, `emailErrorCode` and `emailLastAttemptAt` metadata. Admin list responses also identify `emailMode`. Provider payloads, keys and internal attempt identifiers are not exposed. Statuses distinguish disabled, test restriction, in-progress, provider acceptance, definite rejection and unknown result. The last known status is preserved when configuration is disabled. Creation/email/revocation/acceptance are audited without API keys or raw provider error bodies.

## Reliability and limits

Delivery uses Resend's HTTPS API through the existing maintained HTTPX2 dependency; no additional SDK, queue or infrastructure is needed. A durable payload snapshot and random idempotency key are committed before external I/O. Transport uses a fixed HTTPS endpoint, disables redirects/environment proxies and has a ten-second network timeout. Workspace authorization is checked again after committing preparation, and delivery holds the parent workspace lock to serialize against revocation and membership changes. This can delay writes to that workspace during provider latency; move delivery to an outbox worker when workload warrants it.

Explicit successful resend creates a new attempt. Timeout, transient provider errors or an interrupted attempt retain the same key and exact payload, so retries within the safe window cannot deliberately create a duplicate send. Resend keeps idempotency keys for 24 hours; AgentOps stops uncertain retries after 23 hours and asks an administrator to check the provider dashboard. Verify uncertain outcomes before revoking/recreating, since that is a new invitation and could produce another email.

There is a 60-second per-invitation cooldown and a ten-attempt-per-workspace rolling minute limit. Background retries and a delivery worker are not implemented: admins retry explicitly. No delivery/bounce webhook is configured, so provider acceptance remains distinct from delivery confirmation. Global email quotas/abuse controls and worker/webhook processing remain deployment follow-ups. Existing invitation expiry and current-inviter-authority checks remain in force.

## Verification

Run the normal SQLite/PostgreSQL backend suites and migration checks. `tests/test_email_delivery.py` intercepts the HTTP transport to cover the real Resend request contract, sanitized failures, timeout uncertainty, safe retries, recipient restriction, escaping, cooldown, authorization and configuration validation. No external emails are sent.

`PLAYWRIGHT_CHANNEL=chrome .venv/bin/python scripts/test-e2e.py` exercises desktop/mobile status and resend behavior against the guarded, isolated test backend. The test runner explicitly disables live email and the harness substitutes provider outcomes only inside `agentops_e2e`. Production has no mock transport fallback. Browser screenshots are under `docs/evidence/workspaces/invitation-email-*`.

Live-provider testing is pending your private API-key/test-recipient configuration. Public recipient delivery is pending a verified domain. Production release/merge remains subject to owner approval.

## Verified official references

- [Send email REST API](https://resend.com/docs/api-reference/emails/send-email)
- [Idempotency and its 24-hour lifetime](https://resend.com/docs/dashboard/emails/idempotency-keys)
- [Shared test-domain recipient restriction](https://resend.com/docs/knowledge-base/403-error-resend-dev-domain)
- [API-key management and permissions](https://resend.com/docs/dashboard/api-keys/introduction)
