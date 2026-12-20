# Agent registry verification — 20 December 2026

Implemented scope: workspace-scoped native configuration drafts, external metadata registration, ownership/risk/tags/lifecycle, immutable configuration snapshots and version comparison. See [feature guide](../../AGENT_REGISTRY.md) and [ADR-008](../../decisions/ADR-008-agent-registry.md).

## Executed checks

- PostgreSQL backend suite: **93 passed**. Includes foundation authentication/workspace tests, registry authorization/isolation, CSRF, validation, idempotent retries, stale edits, snapshots and concurrent updates.
- Full Playwright suite with installed Chrome: **28 passed**, desktop 1440×1000 and mobile iPhone-sized viewport. Covers real HTTP callbacks against the isolated test provider, membership gates, invitations with simulated email outcomes, dashboard, native creation/editing/version comparison, conflict recovery, external registration and Viewer restrictions. Test-only services use a separate database; production authentication has no mock fallback.
- Production Next.js build and TypeScript validation passed.
- Ruff lint and formatting checks passed; git diff whitespace check passed.
- Disposable PostgreSQL migration check passed: upgrade, no schema drift, direct version UPDATE rejected by the database trigger, rollback and preservation of existing foundation data.

The mobile account-menu regression revealed during combined testing was corrected with an explicit accessible button name and the browser suite rerun successfully. Separate Viewer browser contexts use the matching desktop/mobile viewport.

## Browser evidence

Actual browser captures with isolated fixture data, not generated designs:

| Flow | Desktop | Mobile |
| --- | --- | --- |
| Native configuration | [PNG](native-configuration-desktop.png) | [PNG](native-configuration-mobile.png) |
| Native overview | [PNG](native-overview-desktop.png) | [PNG](native-overview-mobile.png) |
| Version comparison | [PNG](version-comparison-desktop.png) | [PNG](version-comparison-mobile.png) |
| External coverage | [PNG](external-overview-desktop.png) | [PNG](external-overview-mobile.png) |
| Registry | [PNG](registry-desktop.png) | [PNG](registry-mobile.png) |
| Viewer configuration | [PNG](viewer-configuration-desktop.png) | [PNG](viewer-configuration-mobile.png) |

## Security and practical limits

Workspace membership is checked server-side on every request; write authority is Admin/Agent developer and ownership reassignment is Admin-only. Writes lock workspace authority, use optimistic revisions and database uniqueness constraints. Configuration payloads are excluded from audit metadata. Version history is bounded, details are fetched on demand, and snapshots reject direct database updates; a database owner can still alter schema. Secrets must never be entered into instructions or endpoint metadata.

Native model references are configuration values, not verified model connections. External registration makes no outbound calls and reports Not connected / Not enforced. No Playground execution, deployment, telemetry ingestion, model spend or live external enforcement is included. Audit presentation remains deferred. Microsoft live sign-in and real Resend inbox delivery are separate outstanding verifications; simulated browser email outcomes do not prove inbox delivery. No main merge or production-release approval is implied.
