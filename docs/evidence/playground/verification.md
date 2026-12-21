# Playground verification — 20 December 2026

Implemented feature: initial local LangGraph Playground with pinned saved drafts/versions, private sessions, streamed text, cancellation, persisted run status/usage and safe error states. See [feature/setup guide](../../PLAYGROUND.md) and [approved runtime decision](../../decisions/ADR-010-native-playground.md).

## Executed checks

- **125 PostgreSQL backend tests passed** across authentication, workspaces, registry, Models and Playground.
- **111 SQLite tests passed, 14 skipped**; PostgreSQL covers the skipped concurrency and asynchronous execution integrations.
- **36 browser tests passed together**, desktop Chrome and mobile-sized Chromium, including the existing product flows and new Playground journeys.
- Production Next.js build/TypeScript, Ruff lint/formatting and whitespace checks passed.
- Disposable PostgreSQL schema upgrade/drift/rollback and legacy-data preservation passed.
- Dependencies pinned: LangGraph 1.3.5, provider SDK 3.74.1 and resolved transitive packages; existing locked packages were not upgraded.

## What the tests establish

Backend coverage includes pinned-session retries, private ownership, workspace isolation, lower-role/CSRF denials, connection drift and historical-snapshot preservation, duplicate run requests, active-run limits, real LangGraph message history, safe provider failures, timeout, cancellation, worker interruption/recovery, output/prompt/turn bounds, missing credentials, and stopping work after membership revocation, authentication expiry, logout or account disablement.

An offline transport exercises the real provider SDK's request serialization and verifies deployment selection, output-token cap, usage request and non-redirecting/non-proxy client configuration. It makes no external model request. Local graph tests disable hosted tracing even when the ambient tracing flag is set.

Browser tests select a saved version, stream a response, inspect persisted usage, reload history, observe partial text while a second run remains active, cancel it, show a sanitized provider failure and verify the disabled-execution state. Tests run through the real same-origin Next.js proxy. They caught and verified a fix for global security headers overwriting no-transform, which had allowed compression to buffer SSE until completion. The server retains no-store and no-transform for event streams; the proxy timeout exceeds the runtime deadline.

## Actual browser screenshots

| State | Desktop | Mobile |
| --- | --- | --- |
| Completed run | [PNG](completed-desktop.png) | [PNG](completed-mobile.png) |
| Streaming before cancellation | [PNG](streaming-desktop.png) | [PNG](streaming-mobile.png) |
| Live execution disabled | [PNG](disabled-desktop.png) | [PNG](disabled-mobile.png) |

Images show isolated test fixtures, not production/provider responses. The offline provider exists only in the guarded test server, never as an application fallback.

## Limits and remaining verification

No paid Azure request or cloud provisioning was performed. The review app starts with PLAYGROUND_ENABLED=false. Live interoperability and model/deployment parameter support require approved Azure access and usage limits. Costs are not calculated; missing usage remains Unknown. Cancellation cannot guarantee that the provider did not already perform billable work.

This is the first R3 execution increment, not full R3 acceptance. The executor uses bounded in-process tasks, not a durable distributed queue. Hard-crashed work is marked interrupted after a stale heartbeat on the next scoped read; it is never replayed automatically. Tools, RAG, approval interrupts, scheduling, fallback, external-agent invocation and Phoenix export are not implemented here. Audit presentation remains deferred. Main is not merged by this feature verification.
