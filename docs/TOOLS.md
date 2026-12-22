# Tools & Integrations — catalog, grants and local built-ins

## Working flow

An Admin opens Tools & Integrations → Register tool, enters identity/owner/risk, selects a kind and saves its contract. Every registration has version 1; editing saves a new immutable version. Version history can inspect saved schemas/configuration. Updating a tool requires existing grants to be reviewed against the new version.

On Grants, choose a native agent and review access for the current tool version. Configure a maximum argument size (128–16,384 bytes; default 8,192), update it with optimistic revision checks, or revoke the grant. The state distinguishes configured, review required, revoked, tool disabled and agent archived. A configured grant is not proof of external enforcement or working connectivity. Up to 100 grants and native agent choices are shown in this first UI increment.

For a low/medium-risk enabled built-in, Test built-in selects an agent with a current grant and submits JSON arguments. Both Admin and Agent developer must have active workspace access, and the agent must be native, unarchived and granted the exact current tool version. Another instruction in an agent prompt cannot replace these checks. Direct high-risk tests remain blocked. Eligible local built-ins, including high-risk registrations, can instead request a separate reviewer decision and one-time resume through [Governance](GOVERNANCE.md). External write invocation remains pending. Approver/Viewer read catalog/contracts/grants but cannot test or mutate them.

## Supported kinds and execution depth

| Kind | Current behavior |
| --- | --- |
| Built-in | Actual manual local tests for UTC time and text statistics |
| HTTP | HTTPS endpoint/method and schema metadata; no outgoing request |
| Database | Connection label/purpose and read-only schema metadata; no connection or SQL execution |
| Knowledge | Source label/schema metadata; no retrieval |
| MCP | Server label/remote tool name/schema metadata; no server connection or discovery |

UTC time takes `{}` and returns an ISO UTC timestamp. Text statistics takes `{"text":"Sample text"}` and returns character count, whitespace-separated word count and the number of Python splitlines (empty text has zero lines). Text is capped at 8,000 characters and the grant's encoded UTF-8 JSON byte limit; result data contains only counts. This is not a tokenizer or LLM evaluation.

No Azure account, provider credential or enabled Playground is needed for these manual built-in tests. They perform no model or external calls. Successful direct tests store result metadata and a request fingerprint, not the original text. Governance proposals separately retain exact arguments for requester and authorized reviewer inspection. Audit metadata excludes arguments, result bodies, schemas and endpoint payloads. There is no shared test-result browsing API. Repeat the same request UUID/body to recover its result; conflicting reuse returns 409. Permissions and grant state are checked even before returning a retry result.

Playground currently remains the approved single-model-node runtime: it does not automatically call catalog tools. Tool grants are not attached retroactively to existing Playground session snapshots. Invoking external capabilities or wiring a native tool-call loop needs the corresponding version-pinning, live authorization, approval, timeout/retry and side-effect contract first.

## Schema and policy rules

Input/output contracts use Draft 2020-12. Input is an object. Maximum schema size is 32 KiB, nesting depth 12 and traversal budget 2,000 nodes. Schemas must contain finite JSON values. References (`$ref`, `$dynamicRef`, `$recursiveRef`) are rejected, including local references; inline schemas avoid retrieval and uncontrolled reference recursion. This is a deliberately constrained contract, not support for every possible JSON Schema document.

Built-in operation and schemas cannot be changed by configuration. Register a separate tool to use another built-in. Tool kind is immutable. Non-GET/HEAD HTTP methods are marked write regardless of a caller's claimed read-only effect. Declared write effect or high risk requires approval and cannot be tested through the direct test endpoint; only supported built-ins can use the Governance approval path. Database/knowledge/built-in kinds are read-only in this increment.

URLs must be HTTPS without credentials, query parameters, fragments, localhost names or non-global literal IPs. This registration validation is not a live SSRF-safe invocation adapter or health verification. Future adapters must address DNS/redirects, credential scoping, downstream authorization, side-effect retries and approvals before a request is sent. Never enter secrets in names, schemas, configuration labels or descriptions; this increment provides no credential-value form.

## APIs and data integrity

- GET/POST /api/workspaces/{workspace_id}/tools
- GET/PATCH /api/workspaces/{workspace_id}/tools/{tool_id}
- GET /api/workspaces/{workspace_id}/tools/{tool_id}/versions
- GET /api/workspaces/{workspace_id}/tools/{tool_id}/versions/{version_id}
- PUT /api/workspaces/{workspace_id}/tools/{tool_id}/grants/{native_agent_id}
- POST /api/workspaces/{workspace_id}/tools/{tool_id}/test

List tools with search, kind, limit (1–100, default 25) and offset. Version history returns 50 at a time and supports before-number pagination. Tool detail includes at most 100 grants. Mutations require the existing session/Origin/CSRF checks and active membership. Admin alone changes registry/grants, including when a caller is a global platform administrator: global status is not workspace access. Owners must be active onboarded workspace members. BYO/external-agent grants are not supported until mediated integration is defined.

Registration is retry-safe using request UUID/fingerprint and workspace/name uniqueness. Updates require expected_version. Grants require the reviewed version and expected_revision for updates. Parent workspace locks serialize competing edits, test retries and permission changes. Stale requests return 409. Revocation can disable a stale-version grant without approving its new version. Built-in tests validate arguments independently and return generic schema/limit denials without echoing private inputs.

Saved ToolVersion snapshots reject database UPDATE through a migration trigger; no version edit/delete endpoint exists. The migration adds tool/version/grant/test tables. Rollback removes these new tables, so back up any real tool data before rollback; existing foundation/agent/run data is preserved.

## Requirements and reference mapping

Product Overview TL, PRD TL and SRS FR-TL-01/02/04/05 guide this first R5 increment. FR-TL-01 has catalog identity/schemas/owner/version/risk and truthful coverage, rather than verified external health. FR-TL-02/04/05 are exercised on the implemented manual built-in path. Approved HTTP/data invocation, native runtime tool execution/interrupts and FR-TL-06 MCP discovery remain pending; manual built-in approval is now implemented. The sidebar marks Tools, Knowledge and Governance Partial. Audit presentation stays deferred.

The catalog/schema/host-execution boundary was also reviewed against [Microsoft Foundry function calling](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/function-calling); registering a function contract is distinct from executing it in an application. Schema API/reference handling was checked against [python-jsonschema validation](https://python-jsonschema.readthedocs.io/en/stable/validate/) and [referencing documentation](https://python-jsonschema.readthedocs.io/en/stable/referencing/). Validator 4.26.0 and resolved dependencies are pinned; existing locked packages were preserved. A future arbitrary tool-schema invocation validator must separately assess expensive regex/combination schemas; only fixed bounded built-in schemas are executed here.

## Verification boundary

Backend unit/PostgreSQL tests and the production frontend build/typecheck are performed. Browser/visual review and new Tools browser journeys are intentionally deferred by the engineering owner. The standing GitHub workflow is left intact, so a push may still run its existing regression suite; it is not evidence that these new tool screens have been browser-reviewed. No screenshots are fabricated. See evidence/tools/verification.md for executed results and pending review.
