# ADR-009 — Workspace Azure model connections

Status: approved by owner response “Approve Models first”, 20 December 2026.

Add workspace-scoped Azure OpenAI connection metadata using the existing PostgreSQL/SQLAlchemy/Alembic stack. Admin writes; active members read safe configuration. Keys remain in workspace-bound backend environment configuration, never database rows or browser forms. Labels are discovered only by that workspace's Admin. Server-bound credentials prevent independent workspace creators from borrowing global model credentials.

Use public Azure OpenAI resource origins plus a deployment identifier, aligned with current v1 documentation. No inference library or paid calls in this increment. Model status remains Not verified. Reuse workspace locks, uniqueness, retry keys, optimistic revisions, session/CSRF guards and safe audit recording.

Native configurations may bind to a model connection with server-derived deployment/revision. Preserve unlinked legacy references and immutable old snapshots. New selection of disabled/foreign connections is rejected. Runtime resolution of historical connection revisions must be established before snapshot execution.

Owner also requests upcoming modules in navigation. Show truthful development status and dependencies; do not present planning pages as completed features. Keep audit UX deferred and settings/members contextual.

See [Models guide](../MODELS.md) for APIs, environment setup, boundaries, sources and verification.
