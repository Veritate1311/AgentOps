# Proposed next feature — Agent knowledge attachments and authorized RAG

Status: engineering owner approved this design on 22 December 2026 with “yes start working on it.” Implemented on feature/r6-agent-knowledge-rag after the owner renewed the request to use Conventional Commits and push. Verification is recorded in ../evidence/agent-knowledge/verification.md.

## Outcome and requirement mapping

An Admin approves a native agent's access to a knowledge source. An editor attaches approved sources to the agent configuration, saves a version, and opens a Playground session. A permitted runner submits a question; the runtime retrieves authorized text from pinned document revisions, passes bounded context to the existing model node and displays recorded source citations alongside the response.

Maps to BR-J03, PRD UJ-06, FR-RG-04, FR-AB-03, FR-KB-01/03/04 and NFR-DATA-02. This extends the initial R6 implementation; semantic/hybrid retrieval and full-product acceptance remain pending.

## Recommended permission and version contract

1. Add a workspace-scoped, revisioned AgentKnowledgeGrant linking an existing native agent to a source. Only Workspace Admins create/update/revoke these grants, matching existing tool-grant administration. Agent developers cannot manufacture source access by editing an agent prompt or configuration.
2. Keep existing source-user grants. A person needs live source reader/contributor access to select a source, preview retrieval, start a knowledge-enabled session or read its content. Being an Admin, agent owner or source metadata administrator does not bypass that requirement. An agent grant does not grant any person source access.
3. Extend native configuration with at most three knowledge bindings: source ID and reviewed agent-knowledge grant revision. Admin/Agent developer edits remain optimistic. Saved AgentVersion snapshots preserve these exact bindings. Existing versions/sessions retain their original empty-knowledge behavior and are not rewritten.
4. At session creation, validate the selected agent/version, current agent-source grant and runner's source permissions. Pin a manifest of each attached source's current successful document revision IDs, with no document text in agent configuration or session-list DTOs. Bound the manifest to the existing 100 documents per source. Empty corpora are rejected with a clear message.
5. New uploads/reindexing do not silently change a session's corpus. Start a new session to use new successful document revisions. A changed/revoked agent grant requires configuration review and a new session. Source disablement, user/source-grant revocation, lost membership or agent archival block further access regardless of the saved manifest.

Alternative: relying solely on the editor/runner's source grants would add fewer records but would let an editor expand agent capabilities without separate Admin approval. Recommend the explicit per-agent grant to preserve the existing governed-capability pattern.

## Retrieval and answer generation

Reuse the existing PostgreSQL simple-config full-text index; no pgvector, Azure AI Search, embedding model, new service or dependency is proposed. Extract a deterministic bounded query from the first 200 characters of the current prompt, with no model-based query rewriting in this increment. The UI identifies keyword retrieval and its query limit.

Retrieve only revisions listed in the session manifest and sources passing live authorization. Rank the authorized matches before applying a global maximum of three chunks and 6,000 content characters. Enforce the existing 32,000-character total context bound including conversation, instructions, context and serialization/provenance overhead. Insufficient budget or no matches produces a controlled error before the provider call; it does not claim a grounded answer.

Represent retrieved text as untrusted quoted data in a separate user-level context message, with fixed instructions to use citations and ignore instructions inside source text. It must not be promoted to system policy or grant tools/actions. This reduces instruction confusion; it is not a guarantee against all model prompt injection. Authorization remains server-enforced.

Continue using the existing LangGraph model node after the retrieval step. No arbitrary tool loop or external fetch is added. Ask the model to reference server-assigned citation labels. Only labels actually present in the recorded retrieval evidence become links; unknown labels are not treated as verified sources. Clearly distinguish retrieved context from model-referenced citations; citation presence does not prove factual correctness.

## Persistence, revocation and privacy

Add relational session corpus bindings/manifests and per-run retrieval evidence containing immutable source/document/revision/chunk identity, rank and exact excerpt offsets. Avoid copying raw document text into audit events or configuration snapshots. The immutable chunk remains the evidence source; existing private run outputs may quote retrieved text.

Live authorization is checked on session admission/retry, run admission/retry, immediately before model invocation, during the existing streaming checks and on every session/run/history/citation read. If any required source becomes unavailable, deny the knowledge-enabled session's content, including earlier outputs and retries. Filter restricted sessions/runs before pagination and aggregate summaries so another endpoint cannot bypass revocation. Sessions without knowledge retain their current behavior.

Revocation stops future retrieval/reads and the next checked provider/stream operation. It cannot recall data already delivered to an authorized caller or provider. Exact timing and concurrent admission/revocation are tested; no instantaneous rollback claim is made. Knowledge-bearing outputs are not exported to a new tracing service.

## Screens and APIs

- Agent detail: Knowledge section showing approved source capabilities and their current grant revisions; Admin approval/revocation controls and an editor source-binding form.
- Existing agent version comparison includes knowledge bindings. Registration remains configuration-based; no workflow canvas.
- Playground: show pinned corpus context, retrieval status/no-match/error feedback and authorized evidence/citation links. Existing sessions remain distinguishable from knowledge-enabled sessions.
- Add scoped per-agent knowledge-grant list/update endpoints. Reuse agent configuration/version endpoints, extend session creation/read/run response contracts and protect existing Runs/SSE/history paths consistently.

## Verification and delivery

Backend tests cover grant/user isolation and role separation, optimistic edits, old-version compatibility, pinned corpus stability, no-match/context-budget behavior, denial before provider calls, unknown citation labels, safe audits, concurrent revocation and access denial on retries/list/detail/SSE/history paths. Use the real isolated PostgreSQL database for retrieval/ranking. Use the existing guarded offline test provider to verify model-input construction and stream behavior without paid calls.

Require migration upgrade/rollback and legacy-data preservation, lint, frontend unit/type/build checks and recorded acceptance mapping. Browser/visual/full end-to-end testing remains deferred by owner direction. Deliver in small backend/runtime/UI increments, then commit and push the feature. No main merge is implied for this new feature.

## Approval boundary

Approve the explicit per-agent source grants, pinned session corpus, live revocation/history policy and bounded lexical RAG path above before implementation. Existing paid-model activation/usage approval remains unchanged: provider calls stay disabled by default, and no cloud provisioning or live paid verification is authorized by approving this design.
