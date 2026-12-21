# Tools & Integrations verification — 21 December 2026

Implemented increment: workspace tool catalog, immutable versions, version-pinned native-agent grants and manual read-only UTC time/text statistics tests. See [Tools guide](../../TOOLS.md) and [ADR-012](../../decisions/ADR-012-tools-catalog-and-local-tests.md).

## Executed checks

- 153 PostgreSQL backend tests passed, including concurrent tool edits/tests and retry serialization.
- 137 SQLite backend tests passed; 16 PostgreSQL-dependent cases skipped.
- Production Next.js build, including TypeScript checks, passed.
- Ruff lint/format and Git whitespace checks passed.
- Disposable PostgreSQL migration upgrade, rollback, legacy-data preservation and zero schema drift passed. The new tool-version trigger rejects snapshot updates.

These checks were rerun after resuming the interrupted conversation. PostgreSQL checks used the isolated agentops_test and agentops_migrations databases; sandbox access to the local database required approval.

## Acceptance coverage

API tests cover catalog creation/search/filtering, schema restrictions, owner validation, immutable version history, optimistic edits, per-agent grants, stale-version review, revocation, active membership and workspace isolation. They exercise both built-ins, denied invocations without an eligible grant, argument/schema limits, safe audit metadata, retry recovery and conflicting request reuse. Registration makes no outbound request.

This supplies partial evidence for FR-TL-01/02/04/05 on the implemented manual built-in path. It does not establish acceptance of the full R5 release.

## Pending verification and capabilities

Browser and visual testing remain explicitly deferred by the engineering owner. No new Tools browser journeys or screenshots were executed or produced for this increment; build success does not verify browser behavior.

HTTP/database/knowledge/MCP records are configuration metadata only. External invocation, credential custody, connectivity checks, MCP discovery, native Playground tool calling and sensitive-action approvals remain pending separately approved work. High-risk/write tests are denied. No paid model request or cloud infrastructure was needed.
