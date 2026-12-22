# Agent knowledge/RAG verification — 22 December 2026

Owner-approved scope: [design](../../plans/AGENT_KNOWLEDGE_RAG.md), [ADR-014](../../decisions/ADR-014-agent-knowledge-rag.md) and [implementation guide](../../AGENT_KNOWLEDGE.md).

## Executed

- **201 PostgreSQL backend tests passed; 2 SQLite-only checks skipped.** The RAG module contributes 16 passing PostgreSQL cases and one SQLite-only skip.
- **175 SQLite backend tests passed; 28 PostgreSQL-dependent checks skipped.** The RAG module contributes 12 passing SQLite cases and five skipped provider/retrieval cases.
- Ten frontend unit checks passed, including structured knowledge-binding version differences.
- Frontend production build and TypeScript checks passed.
- Ruff lint/format and Git whitespace checks passed.
- PostgreSQL migration upgrade, zero schema drift, immutable corpus/evidence UPDATE/DELETE denial, deliberate unsafe-downgrade refusal, empty-feature rollback/re-upgrade and legacy-data preservation passed.

Tests exercise independent user/capability grants, stale/duplicate/unknown bindings, old/new version snapshots, atomic empty-source rejection, restricted history/list/summary/SSE/retry access and unchanged knowledge-free history. Real PostgreSQL cases verify pinned-corpus retrieval after reindex, no-match/context-budget denial before provider invocation, exact recorded citation labels and mid-stream source revocation. The real local LangGraph path uses a guarded offline provider fixture; no live paid provider calls occur.

Migration checks use the dedicated agentops_migrations database. Their expected downgrade refusal emits a controlled error, after which the script verifies preserved data and intentionally tears down only synthetic fixtures before proving the supported rollback. PostgreSQL regression tests use agentops_test. Application data was not migrated or reset.

## Publication and verification boundary

Permission-review timeouts initially prevented Git/database commands from running. After the owner renewed the request to commit/push using Conventional Commits, access was restored and the required checks above completed. The RAG feature is delivered on feature/r6-agent-knowledge-rag, separately from the preceding Knowledge UI commits.

The paid-execution default remains disabled. No cloud provisioning, live paid provider calls or browser/visual/E2E tests were performed. E2E acceptance remains deferred by owner direction. The feature commit uses [skip ci] while the existing remote workflow still includes browser tests; GitHub Actions are skipped for this push, and the local results above are the verification evidence. Full R6/production acceptance remains outstanding.
