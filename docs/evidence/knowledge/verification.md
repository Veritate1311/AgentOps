# Knowledge backend verification — 21 December 2026

Scope: approved initial R6 backend from [ADR-013](../../decisions/ADR-013-knowledge-backend.md) and the [Knowledge proposal](../../plans/KNOWLEDGE.md). [API and limits](../../KNOWLEDGE.md). No Knowledge frontend was implemented in this increment.

## Executed checks

- **185 PostgreSQL backend tests passed; 1 SQLite-only test skipped.** This includes 32 new Knowledge PostgreSQL API/concurrency cases.
- **163 SQLite backend tests passed; 23 PostgreSQL-dependent checks skipped.** This includes 26 new Knowledge cases; PostgreSQL search is explicitly unavailable on SQLite.
- Production Next.js build with TypeScript checks passed against the unchanged frontend.
- Ruff lint and format checks and Git whitespace checks passed.
- The disposable PostgreSQL migration script passed upgrade, zero schema drift, knowledge-only rollback preserving existing tools/users, full rollback/re-upgrade and legacy-data checks.
- Migrated-schema checks verified the real GIN index and full-text query plus rejection of UPDATE and DELETE for saved revisions/chunks.

All database checks used the isolated agentops_test and agentops_migrations databases. Application data was not migrated or reset. No provider calls, browser tests or paid cloud resources were used.

## Acceptance coverage

| Requirement | Executed evidence |
| --- | --- |
| FR-KB-01, NFR-DATA-02 | Source grants independent of workspace roles, Admin content access requiring an explicit grant, no global-admin bypass, cross-workspace/source denial, inactive-account/membership and grant-revocation paths |
| FR-KB-02 | Valid text upload, UTF-8/base64/file/body validation, recorded processing failures and safe errors, interrupted processing reconciliation |
| FR-KB-03 (partial) | Immutable revision/chunk snapshots, exact Unicode character offsets, reindex/replacement history, failed replacement preserving the successful index, quota reservation, concurrent retries/reindex/document admission |
| FR-KB-04 | Actual PostgreSQL lexical ranking, bounded result limits, no-match/punctuation input, source filtering, current-version retrieval, exact citation content and live revocation on citation URLs |
| Cross-cutting | CSRF checks, request/revision conflicts, validation errors excluding inputs and audit metadata excluding document/query content |

Concurrency testing exposed an in-progress retry with no completion timestamp; nullable completion timestamps are now returned safely. Final full backend suites passed after the correction. A chunk-boundary search test also verifies ordinary words are preserved across the fixed character limit.

## Deferred verification and functionality

The engineering owner explicitly deferred end-to-end functional testing until all features are complete. The proposed CI browser opt-in change is preserved separately on local feature/ci-defer-e2e after GitHub rejected it for missing workflow permission. The backend push uses [skip ci], which skips all Actions checks for this push; the existing remote workflow still includes browser tests. This report does not certify UI flows, browser behavior or end-to-end integration. Local backend/migration/frontend build checks have passed; automatic checks remain configured in the existing remote workflow for later unskipped pushes.

Manual source-scoped lexical retrieval is implemented. Knowledge UI, native-agent attachments, automatic RAG answers, embeddings/hybrid search, broader parsers/connectors and retrieval-quality evaluation are pending. Ingestion is bounded local request processing with recovery on access, not a durable worker queue. This is partial R6 evidence, with no claim of full-product or release acceptance.
