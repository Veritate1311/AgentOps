# Agent knowledge attachments and lexical RAG

Implementation status, 22 December 2026: backend/runtime/UI implementation under approved ADR-014. Source capabilities, versioned attachments, pinned corpus retrieval and protected private history are implemented. Browser/E2E and live paid-provider acceptance remain deferred. See [verification](evidence/agent-knowledge/verification.md).

## Working flow implemented

1. Create a native draft and an indexed Knowledge source using the existing screens.
2. In the agent's Knowledge tab, a workspace Admin approves the source capability for that agent. Approval requires an enabled source and unarchived agent. It does not grant any person source access.
3. A workspace Admin or Agent developer with their own source reader/contributor grant selects up to three approved sources and saves the attachments. Each attachment records source ID and the reviewed agent capability revision. Source grant revisions and agent edits use optimistic conflicts; a changed capability must be reviewed again.
4. Save an immutable agent version if desired. Versions with knowledge bindings use configuration schema 2; older schema-1 versions remain unchanged. Regular agent edits preserve saved knowledge bindings. Archiving/metadata edits can preserve stale bindings; creating a new knowledge version or session still revalidates them.
5. Start a new Playground session. It pins every attached source's current successful document revisions, at most 100 per source. Source grants and runner access are rechecked. An empty attached source is rejected, with no partially created session.
6. With separately authorized model execution enabled, submit a question. Retrieval uses the first 200 prompt characters as keywords. It ranks only the pinned corpus and passes up to three chunks as untrusted quoted reference data to the existing model node. No matches or insufficient input budget produces a controlled failure before any provider call.
7. Playground and Runs show the recorded references, exact source revision and whether the model used the assigned citation label. Unknown labels remain ordinary model text and never become verified links. Citation links open the source library's live-authorized immutable chunk view.

The source selector/grant table is paginated. Bound source IDs that are no longer visible can be removed. New uploads/reindexing do not change an existing session corpus; create a new session to use new text. No automatic embedding/query-rewrite/model request is used to search.

## Authorization and private history

Both current agent-source capability and current source-user access are required. Agent ownership/global administration cannot replace either grant. Grant revision changes invalidate older session capability reviews. Source disablement, agent archival or lost workspace/source access restricts the entire knowledge session, including saved outputs and retry recovery. Restoring a person's source permission restores only access still permitted by current agent/source state; changed capability revisions need new reviewed bindings/sessions.

Session lists, native run lists/aggregates, direct details, retries, cancellation responses and SSE reads share the same SQL authorization predicate. Filters apply before pagination and summaries. Old sessions without knowledge remain compatible. The worker checks access immediately before starting the provider iterator, while waiting and before persisting new streamed events. Revocation stops later checked operations; already delivered caller/provider data cannot be recalled.

The shared Knowledge source/citation pages remain independently usable by authorized source readers even if an agent's capability was revoked. They reveal source content the person can already read, not the restricted agent output. Retrieved context is never elevated into system policy, and general tool invocation remains disconnected. Model prompt-injection resistance is bounded by the provider; executable permission checks remain server-side.

## APIs and records

All endpoints are workspace-scoped and reuse the existing authenticated Origin/CSRF client:

- GET `/api/workspaces/{workspace_id}/agents/{agent_id}/knowledge?limit=25&offset=0` returns source choices/capabilities, current bindings and role-dependent controls. Admins can see source metadata; other members see personally granted sources.
- PUT `/api/workspaces/{workspace_id}/agents/{agent_id}/knowledge/grants/{source_id}` accepts enabled and optional expected_revision for Admin capability management.
- PUT `/api/workspaces/{workspace_id}/agents/{agent_id}/knowledge/bindings` accepts expected_revision and knowledge_sources entries containing source_id and grant_revision. This preserves the remainder of the saved native configuration.
- Existing agent create/update/version APIs validate changed source bindings too. Save the native draft first, then approve capabilities before attaching sources.
- Existing Playground session/run/SSE and Runs DTOs retain their contracts and add source/document counts or recorded citations. No document text is copied into agent configurations or session manifests.

New tables: agent_knowledge_grants, knowledge_session_sources, knowledge_session_revisions and knowledge_run_evidence. The session knowledge-count marker makes a missing binding fail closed. Corpus/evidence rows are immutable under migration-installed UPDATE/DELETE triggers. Evidence references exact immutable chunks and lexical ranks; audit metadata contains IDs, counts and decisions rather than source text, prompts or snippets.

The existing 32,000-character total context bound includes new serialized reference text and fixed instructions. Output/time/token caps and the one-process runtime remain in effect. This feature does not add durable queues, a tool loop, semantic retrieval, Phoenix tracing or a factual-grounding evaluator.

## Migration and verification boundary

The disposable PostgreSQL migration checks passed. Apply the migration to an application database through its normal reviewed migration/backup process; verification did not migrate application data. Legacy sessions default to zero knowledge sources. The migration allows agent version schemas 1/2 and installs corpus/evidence guards. Rollback is allowed only when no knowledge-bound drafts, RAG sessions or schema-2 versions exist; otherwise it raises a controlled error to prevent history becoming readable through older code. Do not deploy pre-RAG code over a database containing RAG history. Database owners can alter schema; triggers do not protect against privileged schema changes.

The migration verification script includes synthetic corpus/evidence immutability, downgrade refusal, safe empty-feature rollback and legacy-data assertions in its dedicated disposable database. The script executed successfully, including deliberate rejection of an unsafe downgrade and successful rollback after teardown of synthetic test fixtures. SQLite cannot establish PostgreSQL ranking, provider-stream/revocation concurrency or real database trigger behavior.

No live paid provider call or browser/E2E journey was performed. Paid execution defaults are unchanged. Backend and migration verification are recorded in the evidence guide; browser/visual acceptance remains explicitly deferred.
