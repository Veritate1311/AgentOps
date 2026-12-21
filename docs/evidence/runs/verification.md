# Native run investigation verification — 21 December 2026

Implemented feature: private native run history, filters, summaries, recorded details, failure investigation and exact Playground-session links. See [Runs guide](../../RUNS.md) and [ADR-011](../../decisions/ADR-011-native-run-investigation.md).

## Executed checks

- **137 PostgreSQL backend tests passed**, including native run filters, pagination, full-filter summaries and private detail access.
- **123 SQLite tests passed, 14 skipped**; skipped execution/concurrency cases are covered on PostgreSQL.
- **40 desktop/mobile browser tests passed together**, covering the existing product and new Runs journeys.
- Production Next.js build/TypeScript, Ruff lint/format and git whitespace checks passed.
- Disposable PostgreSQL migration upgrade, zero schema drift, rollback and legacy-data preservation passed. The migration adds only an owner/time history index.

## New coverage

API tests verify period/status/agent filters, literal run/session/name search, pagination, average duration, no prompt/output in list responses, detail identity, missing/invalid usage versus reported zero, stale recovery and execution-time names. Another workspace Admin cannot read the owner's private history; platform administration does not bypass membership; cross-workspace detail is denied; Viewer can read their own history until membership is revoked. Invalid/bounded query parameters are rejected.

Browser tests create completed and failed records through the real local LangGraph runtime using the guarded offline test provider, then exercise status filtering, failure detail, recorded usage, unknown trace coverage, exact session reopening, empty searches and reset. Another member sees no private records and receives a safe not-found state for the owner's detail URL. Desktop/mobile layouts were inspected, and active module highlighting persists on detail pages.

## Actual browser evidence

| State | Desktop | Mobile |
| --- | --- | --- |
| Native history | [PNG](history-desktop.png) | [PNG](history-mobile.png) |
| Completed detail | [PNG](completed-desktop.png) | [PNG](completed-mobile.png) |
| Failure detail | [PNG](failure-desktop.png) | [PNG](failure-mobile.png) |

Images show isolated test fixtures, not paid provider results. Production has no mock execution fallback.

## Limits

This is the first R4 investigation increment, not full Phoenix observability. Trace IDs remain null, spans Not collected, costs Not calculated and unknown tokens Unknown. The timeline shows persisted lifecycle timestamps rather than fabricated model/tool/retrieval spans. Private conversation access is unchanged. Phoenix/OTel integration, external telemetry, exports/retention, shared operational audiences, alerts and replay remain separately scoped work. No dependency, service, paid model request or cloud provisioning was added. Live model execution remains disabled in the review app, and no main merge is implied.
