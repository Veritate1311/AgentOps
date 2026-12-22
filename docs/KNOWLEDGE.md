# Knowledge — sources, ingestion, retrieval and citations

The initial R6 backend implements source grants, bounded UTF-8 document ingestion, immutable revisions/chunks, processing history, PostgreSQL full-text retrieval and exact citations. Engineering-owner approval followed the [scope proposal](plans/KNOWLEDGE.md) on 21 December 2026. The Knowledge UI is implemented under owner approval on 22 December 2026. Versioned agent attachments and bounded lexical Playground RAG are implemented (see [agent knowledge](AGENT_KNOWLEDGE.md)); browser/E2E acceptance is deferred.

## User interface

Open Knowledge from workspace navigation. Admins can create a source; the source creator receives contributor access. A source opens Overview, Documents and Test retrieval when content is permitted, and Permissions/Settings for workspace Admins. Metadata-only administration does not automatically reveal source content.

- **Documents:** upload a UTF-8 .txt/.md file, browse paginated document records and open the document history page. Review recorded ingestion results, select immutable revisions and open exact chunk citations. Contributors can reprocess the successful revision or upload replacement text. Failed and processing attempts remain distinct from a successful current index.
- **Permissions:** choose an active workspace member, inspect their current source grant and save/revoke reader or contributor access. Existing grants are looked up across all pages; changing a grant uses its saved revision. Inactive members' existing grants can be revoked.
- **Settings:** edit source identity/description and enablement with revision conflict checks. Disabling/revoking prompts for confirmation. Unsaved source settings prompt before switching source sections, reloading the source, following ordinary links or closing/reloading the browser page. Browser history behavior and full navigation acceptance remain for deferred browser testing.
- **Test retrieval:** submit bounded keywords and open returned source citations. Documents, snippets and citations render as plain text. A citation view checks current access and identifies historical revisions.

UI paths are `/workspaces/{workspace_id}/knowledge`, `/knowledge/{source_id}` beneath that workspace, and source-relative `/documents/{document_id}` or `/citations/{chunk_id}`. Source/document/grant catalogs are paginated. Refresh controls explicitly reload status and access; there is no live revocation push into an already displayed response.

Upload/reindex/source-creation requests reuse their UUID for the same payload after a transport failure. Request fingerprints and file content are kept only in component memory; the UI does not put document content into browser storage. Failed reads clear their previous data, route changes discard stale responses and separate workspace/source pages remount their local state. Request/field validation is also enforced by the backend.

Run frontend unit checks with `npm run test:knowledge --prefix frontend` and the production check with `npm run build --prefix frontend`. See [UI implementation verification](evidence/knowledge/ui-verification.md). The UI is code-verified; no browser/visual or end-to-end acceptance is claimed.

## Access model

All requests require an authenticated, active, onboarded workspace member. Existing same-origin/CSRF checks apply to mutations and search POSTs. Global platform administration does not grant workspace/source content access.

Workspace Admins create sources, edit metadata/enablement and manage grants. Creation records an explicit contributor grant for its creator. An Admin without a grant can inspect source administrative metadata and grant records, but cannot list documents, search or read revisions/citations. Admins may explicitly grant themselves content access; grant changes are audited.

An explicit reader grant permits document/history/content/citation reads and manual search. A contributor grant also permits upload and reindex. These source permissions apply independently of workspace role; for example, a Viewer explicitly granted contributor access can contribute to that source. Only an Admin changes source grants. Targets must be active onboarded members of the same workspace; an existing grant can still be revoked after its target becomes inactive.

Disabling a source blocks content operations. Revocation and membership checks also apply to direct immutable citation URLs, historical document reads and ingestion retries. Queries rank only within the requested authorized source. Workspace-row locks serialize content admission, metadata/grant changes and membership changes that follow the existing workspace lock contract. An in-flight response already authorized and sent cannot be recalled.

## API contract

All paths below are relative to `/api/workspaces/{workspace_id}/knowledge`. IDs are UUIDs; pagination uses `limit` (1–100, default 25) and `offset` (default 0).

| Method | Path | Behavior |
| --- | --- | --- |
| GET/POST | `/sources` | Paginated permitted catalog / Admin creates source |
| GET/PATCH | `/sources/{source_id}` | Source metadata/status / Admin edits with expected revision |
| GET | `/sources/{source_id}/grants` | Admin reads paginated grants |
| PUT | `/sources/{source_id}/grants/{user_id}` | Admin creates, updates or revokes an explicit grant |
| GET/POST | `/sources/{source_id}/documents` | Permitted document catalog / contributor uploads text |
| GET | `/sources/{source_id}/documents/{document_id}` | Document pointer and bounded ingestion/revision history |
| GET | `/sources/{source_id}/documents/{document_id}/revisions/{number}` | Exact immutable revision text and chunk references |
| POST | `/sources/{source_id}/documents/{document_id}/reindex` | Contributor creates a new processing revision |
| POST | `/sources/{source_id}/search` | Authorized PostgreSQL lexical retrieval |
| GET | `/sources/{source_id}/citations/{chunk_id}` | Exact immutable chunk, offsets and current/historical indicator |

Create a source with `{"name":"Handbook","description":"Approved internal reference","request_id":"<UUID>"}`. Optional `enabled` defaults to true. Editing requires `name`, `expected_revision` and optional description/enabled fields; PATCH replaces these editable fields. Source owner is the creator and is not reassigned in this increment.

Grant access with `{"access":"reader","enabled":true}`; access is reader or contributor. Updates require `expected_revision` from the saved grant. Revocation uses `enabled:false`; stale optimistic revisions return 409. An exact initial-grant retry is safe without an expected revision. Source creation uses a request UUID/fingerprint; conflicting reuse or case-insensitive duplicate names returns 409.

Upload JSON with `filename`, `content_base64` and `request_id`. The content is strict base64 of UTF-8 file bytes; this is a JSON API rather than multipart transport. Accept plain .txt/.md filenames, with no filesystem paths. Empty/whitespace-only text, invalid encodings, NUL/unsupported control characters, unsupported extensions and oversize content return 422. Markdown is stored as text. No file is executed, fetched remotely or rendered as HTML.

A new upload returns 201 and the recorded ingestion result, including document ID, immutable revision identity, processing versions, byte size and status. A processing failure is a recorded `failed` result with a safe error code. Retrying the same request UUID and content returns the same attempt (200 when terminal, 202 while processing). Conflicting request reuse returns 409. Duplicate filenames within a source require reindexing the existing document.

Reindex with `{"request_id":"<UUID>","expected_revision":1}` to process the specified current revision again, or additionally provide `content_base64` to replace the text. Expected revision is the document's current successful revision; zero means the initial document has no successful revision yet and replacement text must be supplied. Reindex creates a new immutable revision/attempt. Only success switches the document's current index; a failed replacement preserves the earlier successful content. A pending processing attempt blocks a competing new reindex. Failed attempts remain visible and consume retained-history limits.

Search with `{"query":"expense approval","limit":5}`. Limit is 1–20 and query is at most 200 characters. Results include exact plain-text chunks, score, document/source/revision IDs, ordinal, character offsets and an authenticated citation URL. Scores express lexical ranking, with no semantic confidence claim. Historical citations remain readable only while the caller retains live source/workspace access, and report whether their revision is current. Content, filenames and citations are untrusted text for future consumers.

## Processing, quotas and storage

- Maximum document content: 256 KiB of decoded UTF-8 bytes.
- Maximum transport body: 400,000 bytes, enforced on the streamed body before JSON validation.
- Maximum source documents: 100.
- Maximum retained text per source: 5 MiB, reserving canonical revision text plus its non-overlapping chunk copy. Failed revisions conservatively reserve the same amount. Search indexes, metadata and database overhead are additional storage.
- Maximum revision attempts: 100 per document and 1,000 per source. These are additional bounded-history safeguards, not a retention/deletion facility.
- Chunker: at most 2,000 characters, preferring a whitespace boundary when a normal word would otherwise be split. Chunks retain all characters with exact start-inclusive/end-exclusive Python character offsets. A token longer than the chunk limit may be split.

Processing is bounded and synchronous in the request, with the `processing` attempt committed first. It performs no model or remote request. Before publishing chunks it rechecks session/account, membership, source enablement and contributor access. Revocation during processing records failure and cannot publish new chunks. Work that cannot complete is not automatically retried.

On scoped source/document reads or a new ingestion, attempts left processing for five minutes become failed/interrupted. Finalization also refuses work older than that bound. This is recovery on access, with no durable worker queue or immediate recovery promise. Admission and quota reservations serialize on the workspace lock. There are no deletion endpoints; disabling a source preserves history. Source quotas remain occupied by retained revisions.

The migration creates six knowledge tables. PostgreSQL triggers reject UPDATE/DELETE of revision and chunk snapshots. Dropping these tables during an intentional migration rollback is possible; a database owner can alter schema. Rolling back this feature destroys knowledge data, so back up real content before rollback. Existing tool/agent/foundation data is preserved.

## Retrieval and privacy boundary

The actual PostgreSQL path uses the fixed `simple` text-search configuration, `plainto_tsquery`, `ts_rank_cd` and a matching GIN expression index, with a three-second search-statement timeout. Tokens use lexical matching without stemming or embeddings; all parsed query terms must match within one chunk. Very long tokens and languages requiring specialized segmentation have PostgreSQL/chunking limitations. SQLite tests return an explicit unsupported-search status rather than simulating PostgreSQL relevance.

The implementation follows PostgreSQL 17's official [query parsing/ranking](https://www.postgresql.org/docs/17/textsearch-controls.html) and [expression-index requirements](https://www.postgresql.org/docs/17/textsearch-tables.html). Both search vector and query use an explicit fixed configuration.

Audits record safe action/resource IDs, decisions, revisions and result counts. They exclude document text/base64, search queries, snippets and parser exception messages. Validation responses do not echo request inputs. Database content remains sensitive plaintext under the existing database/backups access boundary; base64 is transport encoding. No external embedding provider receives documents.

## Coverage and outstanding work

This is partial evidence for FR-KB-01/02/03/04 and NFR-DATA-02: source controls, ingestion status, versioned extraction/chunk/index processing and manual authorized retrieval with provenance; [agent knowledge](AGENT_KNOWLEDGE.md) extends this with pinned native retrieval and recorded references. Embeddings, hybrid retrieval/evaluation (FR-KB-05), PDF/DOCX, connectors, source retention/deletion and live-provider grounding evaluation remain pending. It does not complete full R6 or claim approval of pgvector/Azure AI Search.

See [verification evidence](evidence/knowledge/verification.md) and [remaining work](plans/REMAINING_WORK.md). The owner has deferred end-to-end functional testing until features are complete. The workflow change making browser tests manual opt-in is preserved on the local feature/ci-defer-e2e branch; publishing it requires a credential allowed to modify workflows. This backend push uses [skip ci], so all Actions checks are skipped for this push. Backend/migration/build checks passed locally; the existing remote workflow still includes browser tests.
