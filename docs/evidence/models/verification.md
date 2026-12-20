# Models and platform navigation verification — 20 December 2026

## Implemented

Persisted workspace-scoped Azure OpenAI deployment connection configuration, Admin create/edit/enable controls, member read access, environment-backed workspace credential labels, native agent connection selection, immutable-snapshot compatibility and the requested visible module navigation. Upcoming modules explicitly disclose their status; audit presentation remains deferred. See [Models guide](../../MODELS.md) and [ADR-009](../../decisions/ADR-009-model-connections.md).

## Executed evidence

- Complete PostgreSQL suite: 108 passed, including concurrent model edits. After adding malformed workspace-ID validation, all 15 Models tests passed again.
- Full browser regression: the 30 existing/navigation checks passed. Both Models journeys then passed on desktop and mobile after success-message assertions were narrowed to distinguish them from simultaneous loading statuses. Total 32 browser scenarios verified across these runs. CI runs the entire suite together from the committed source.
- Production Next.js build/TypeScript passed. Ruff lint, formatting and git whitespace checks passed.
- Disposable PostgreSQL migration upgrade, zero drift, rollback and preservation of legacy account/workspace/registry data passed.
- Actual screenshots: [desktop model catalog](catalog-desktop.png), [mobile model catalog](catalog-mobile.png), [desktop navigation](../modules/navigation-desktop.png), [mobile navigation](../modules/navigation-mobile.png).

Browser journeys create/reload/edit a connection, bind it to a native agent and verify the stored connection/deployment, inspect read-only model details as Viewer, and reject Viewer writes. Navigation checks visit each planned module, verify truthful status, retain account-menu access and check horizontal page overflow. A pre-hydration navigation issue was fixed by disabling interactive shell controls until hydration completes.

## Security and limitations

Keys are held only in server environment bindings scoped by workspace UUID. Database/API/audit content contains references rather than key values. Active membership is checked on every read/write; Admin alone mutates models or discovers credential labels. Writes reuse session/Origin/CSRF protection, workspace locks, database uniqueness, retry keys and optimistic revisions. Tests cover foreign workspaces, unsafe endpoints, missing credentials, stale edits, simultaneous writes and snapshot preservation.

No live Azure request, paid inference, endpoint health check or provisioning was performed. Credentials configured does not prove connectivity. Public Azure OpenAI resource origins only; custom gateways and sovereign clouds need a subsequent contract. Exact connection-revision resolution must be established before executing historical snapshots. Legacy deployment references are preserved. Playground/runtime and usage limits require the next approval before paid calls.
