# ADR-006 — Optional Resend invitation email

Status: Resend integration requested by the engineering owner, 13 December 2026. Domain acquisition/verification and live testing deferred. No paid resources, release or merge approval implied.

## Scope

Add outbound invitation notifications to R1 Feature 02. Existing provider authentication, exact recipient matching, explicit invitation acceptance, roles, membership checks and seven-day expiry remain authoritative. Receiving email or opening its review link does not grant access.

## Implementation choices

- Use Resend's documented HTTPS email API through existing HTTPX2, avoiding another dependency or SMTP server.
- Default disabled. Development `resend_test` uses `onboarding@resend.dev` and exactly the privately configured Resend account email. Other recipients are never redirected to that email. Normal `resend` requires a configured sender on the owner's verified domain; the shared sender and production test mode are rejected.
- Persist the invitation before external I/O. Store safe delivery state, provider reference and immutable retry payload/key before sending. A failure preserves in-app acceptance rather than pretending an email was sent.
- Reuse uncertain attempts within a conservative 23-hour retry window; explicit successful resend creates a new key. Resend idempotency lasts 24 hours. Add a per-invitation cooldown and per-workspace rate limit.
- Synchronous, timeout-bounded delivery with a workspace lock avoids another worker or broker at this increment. It can delay workspace administration during provider latency; a background outbox is an operational scale follow-up.
- Provider acceptance is not confirmed delivery. Webhooks, bounce processing, automatic retries and global abuse/usage quotas remain follow-ups before broader launch requirements are finalized.
- Email links use trusted APP_BASE_URL and route to Workspaces for authenticated review. No bearer acceptance token or provider/session secrets are emailed.

## Evidence and remaining configuration

See [EMAIL_DELIVERY.md](../EMAIL_DELIVERY.md) for setup, official references and verification. Owner must privately configure the API key and exact Resend account email for live test sending. A verified domain is required before emailing other recipients. No live email or domain verification is claimed by automated tests.
