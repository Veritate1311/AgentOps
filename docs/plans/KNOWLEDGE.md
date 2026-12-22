# Proposed next feature — Knowledge ingestion and retrieval

Status: engineering owner approved backend implementation, verification and push on 21 December 2026. Knowledge UI implementation was authorized and delivered on 22 December 2026; its browser acceptance remains deferred. End-to-end functional testing is deferred until all features are complete; backend and migration checks remain required.

## Release and outcome

The current navigation and reference-driven delivery proposal mark Knowledge next. Deliver an initial R6 increment mapped to PRD UJ-06, SRS FR-KB-01/02/03/04 and NFR-DATA-02: an authorized user uploads a document, sees processing status, searches indexed content and opens citations identifying the exact document version and chunk.

R5 remains partial: external tool invocation and sensitive-action approvals are still outstanding. Starting this increment does not certify R5 completion or remove its remaining scope.

## Recommended design and alternatives

Reuse Next.js, FastAPI, PostgreSQL, SQLAlchemy/Alembic and existing authentication/audit controls. Store bounded document text, immutable document revisions, ingestion records and chunks in PostgreSQL. Use PostgreSQL full-text search for a real lexical retrieval path with no embedding calls. Label the search method accurately in the UI.

PostgreSQL/pgvector would add semantic retrieval but requires an extension, an embedding model and decisions about credentials, usage, dimensions and reindexing. Azure AI Search would add a separate service, access configuration and operating costs. Recommend full-text retrieval for this increment, leaving the full semantic/hybrid architecture open. This is partial R6 delivery; embeddings and full RAG remain planned.

## User flow

1. Knowledge lists sources, ownership, access and recorded processing status.
2. An Admin creates a source and manages explicit active-member reader/contributor grants. The creator receives contributor access. Contributors may upload/reindex; readers may search/open content. Administrative metadata access alone does not expose document text; an Admin may explicitly grant themselves content access, with an audit record.
3. A contributor uploads UTF-8 .txt or .md content, initially limited to 256 KiB per document, 100 documents per source and 5 MiB of retained text per source. Apply limits to retained revisions as well as current documents. Parse Markdown as text; never execute or render uploaded HTML.
4. A bounded local ingestion operation validates, extracts text, chunks deterministically and creates a searchable document revision. Persist processing/succeeded/failed status and safe error codes. Reindexing creates a new immutable processing revision and switches the current index only after success; an older successful revision remains usable after a failed replacement. Reconcile interrupted processing records explicitly; no durable background queue is claimed.
5. Retrieval testing accepts a bounded query and returns permitted chunks with source, document name, immutable document revision and chunk citation. A document/citation view rechecks live access before returning text. Disabled sources and revoked grants are excluded immediately.

Native-agent attachments and automatic Playground retrieval require a subsequent approved extension to the versioned agent/session context contract. This increment supplies working manual retrieval rather than claiming that agents already use it. PDF/DOCX parsing, remote URL ingestion, connectors, embeddings, hybrid ranking and retrieval-quality evaluation remain later work within full product scope.

## Data and API shape

Workspace-scoped Source and SourceGrant records; Document identity; immutable DocumentRevision and Chunk records; IngestionAttempt status with processor/chunker versions. Preserve provenance and optimistic revisions. Upload/reindex request UUIDs are retry-safe. Use database uniqueness and workspace admission locks consistently with existing features; bound retained data and processing work.

Proposed endpoints under /api/workspaces/{workspace_id}/knowledge:

- GET/POST sources; GET/PATCH sources/{source_id}.
- PUT sources/{source_id}/grants/{user_id}.
- GET/POST sources/{source_id}/documents; GET document detail/revision/status.
- POST documents/{document_id}/reindex.
- POST sources/{source_id}/search; GET an immutable citation/chunk.

Enforce workspace membership and source permissions on every content operation, including direct citation URLs and retries. Search must filter access before ranking/limiting. Do not log document text, search queries or result snippets in audit metadata. Source disablement preserves historical records while denying new content access. Add no external network-fetch path.

## Verification and delivery

Backend tests must cover upload/index/search/citations, empty/no-match results, invalid/bounded files, retained-data limits, replacement failure, interrupted processing, retries/concurrency, cross-workspace denial, contributor/reader permissions and revocation on search and citation access. Exercise PostgreSQL full-text ranking on the real isolated test database; SQLite cannot establish that behavior.

Require migration upgrade/rollback and legacy-data preservation, lint, production frontend build and TypeScript checks. Browser review remains deferred under the owner's standing direction and must be reported as pending. Record evidence, then create a separate feature commit and push on a feature branch; no main merge is implied.

## Approval requested

The engineering owner approved this initial R6 backend scope, PostgreSQL lexical index/content storage, source grant model and stated data limits after reviewing the proposal. No new account, secret, paid model access or cloud provisioning is needed for the proposed increment.
