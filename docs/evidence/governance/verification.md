# Governance verification — 22 December 2026

Scope: [design](../../plans/GOVERNANCE_APPROVALS.md), [ADR-015](../../decisions/ADR-015-governance-approvals.md) and [guide](../../GOVERNANCE.md).

## Executed checks

- Full PostgreSQL backend suite: **220 passed, 2 skipped**. Governance contributes 19 passing cases.
- Full SQLite backend suite: **190 passed, 32 skipped**. Governance contributes 15 passing cases and four PostgreSQL concurrency skips.
- Ten existing frontend unit checks passed; TypeScript and production build passed.
- Ruff lint/format and Git whitespace checks passed.
- Isolated PostgreSQL migration checks passed: upgrade, no schema drift, immutable proposal/decision UPDATE/DELETE denial, refusal to downgrade with approval history, supported empty-feature rollback/re-upgrade and preservation of earlier feature data. Existing RAG rollback guards also passed.

Approval cases cover exact proposal/decision/resume retries, rejection, cancellation, expiry, self-review denial, role/workspace isolation, stale grant/tool/agent/access, proof/argument tampering, input limits/capacity, external-tool denial, direct high-risk bypass denial, terminal local failure and stable UTC result recovery. Four real PostgreSQL races use separate authenticated sessions: identical and competing decision requests, and identical and competing resume requests. Only one local execution occurs.

Backend suites use isolated test databases; migration tests use the dedicated migration database. Expected downgrade refusals are deliberate test results, followed by history-preservation assertions. Synthetic migration fixtures alone are torn down to prove empty-feature rollback. Application data was not migrated or reset.

## Limits

Browser, visual and full end-to-end functional testing remain deferred by the owner until feature completion. Existing frontend unit checks cover shared utilities; they are not new Governance browser acceptance. No live model/provider calls, external tool calls or cloud provisioning occurred. Paid execution remains disabled by default.

Feature and merge commits use `[skip ci]` because the current remote workflow still includes deferred browser tests. Local checks above are the evidence; skipped GitHub Actions are not a passing CI claim. Full R5, external/runtime enforcement and production acceptance remain pending.
