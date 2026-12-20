# Models & Model Management

## Implemented scope and approval

Engineering owner approved Models first on 20 December 2026: workspace-scoped Azure OpenAI deployment connections, Admin-managed configuration, member read access and server-side credential references. This builds on the existing stack; no inference SDK, service or dependency was added. The catalog stores configuration; it does not provision Azure resources, run inference, verify connectivity or enable Playground execution.

Create a connection from Models & Model Management. Provide its name, Azure resource endpoint, deployment name and optional human-readable model label. Save without credentials if Azure access is not available yet. Edit/reload connections and enable/disable them for new agent selections. Search and paginated lists are persisted, with real empty/error/permission states. Credentials configured means only a server key binding is present; it never means the deployment was contacted or healthy.

## Provider contract and source evidence

Current official Microsoft documentation was retrieved through the read-docs workflow before implementation:

- [Foundry endpoint concepts](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/endpoints)
- [Azure OpenAI v1 lifecycle](https://learn.microsoft.com/en-us/azure/foundry/openai/api-version-lifecycle)
- [Switching OpenAI and Azure endpoints](https://learn.microsoft.com/en-us/azure/developer/ai/how-to/switching-endpoints)

Azure OpenAI v1 uses the resource's /openai/v1/ base URL and a deployment name in the model parameter. A model label is not assumed to be the deployment name. Store a normalized public Azure resource origin and deployment separately. Resource-root URLs and /openai/v1/ URLs are accepted; userinfo, custom hosts, ports, query strings and other paths are rejected. Sovereign clouds/custom gateways are not supported in this first provider contract. This validation is not a substitute for destination/DNS/redirect controls when live requests are introduced.

## Credentials — optional until live execution

Use only the backend's ignored .env. Copy the workspace UUID from its URL; add a server binding under that exact workspace:

```dotenv
MODEL_CREDENTIAL_BINDINGS={"your-workspace-uuid":{"legal-azure":"your-actual-azure-resource-key"}}
```

The example is a schema, not a working credential. Never paste keys into chat, names, instructions, endpoints or the browser form. Restart FastAPI after changing environment settings. The Admin's Credential reference dropdown will show legal-azure for that workspace. Keys are parsed as SecretStr, excluded from configuration reprs, and never returned by APIs, stored in database rows, or written to audit metadata. Reference discovery is Admin-only. Other workspaces cannot discover or attach the binding, including users who independently create workspaces. An existing reference whose key is removed reports Missing; it is not silently replaced.

No Azure account, purchase or key is needed to test catalog persistence with a valid configuration URL, but such a row remains Not verified. Real execution later requires actual Azure resource/deployment access, approved usage limits, runtime design and cost approval. Microsoft recommends Entra/keyless authentication for production workloads; that identity integration remains a subsequent contract rather than an implied capability of this catalog.

## Permissions, APIs and data integrity

All endpoints require authenticated, onboarded, active workspace membership. Admin alone creates/edits connections and lists credential labels. Agent developer, Approver and Viewer can read safe model metadata. Global platform administration does not grant content access.

- GET/POST /api/workspaces/{workspace_id}/models
- GET/PATCH /api/workspaces/{workspace_id}/models/{model_id}
- GET /api/workspaces/{workspace_id}/model-credential-references

Lists accept search, limit (1–100, default 25) and offset. Mutations use existing exact-Origin/CSRF validation, workspace locks, database-unique normalized names and optimistic revision checks. Create requests require a retry UUID and persist a fingerprint. Repeating the same request returns the original result; conflicting reuse returns 409. Stale updates return 409. No delete or live verification endpoint is exposed. Safe audit events contain model IDs/revisions only.

## Native agent compatibility

Native configuration now offers a workspace connection selector (latest 100 catalog entries). Server-side agent writes validate connection membership and reject newly selecting disabled connections. Existing agents bound to a disabled connection may still save their configuration; disabling does not delete history. The server derives the deployment reference and connection revision rather than trusting client claims. Selecting a connection records its UUID, deployment and revision in saved configuration and subsequent immutable snapshots.

Existing unlinked deployment references remain valid and visible for compatibility. Historical snapshots are never rewritten when a model connection changes. Before implementing execution from snapshots, the runtime must resolve an exact connection revision or reject drift; this increment does not execute snapshots using mutable current settings.

## Navigation and next increment

The owner's requested modules are visible with explicit statuses. Models and Agents & Registry are working; Playground now supports gated local native execution with private sessions and saved runs; see PLAYGROUND.md. Native run investigation is now implemented with private history and details; full span tracing remains open. Tools, Knowledge, Observability, Evaluations, Governance and Cost remain planned. Deployments & Versions is partial: immutable agent configuration versions are available, hosting/promotion/rollback are not. Audit presentation remains deferred and Administration stays in the account menu.

LangGraph is now approved and the first Playground increment is implemented. Live execution still requires real model access and approved usage limits before paid calls. Models acceptance does not authorize those calls or provisioning.
