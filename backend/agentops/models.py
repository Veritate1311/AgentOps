from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    literal_column,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now():
    return datetime.now(timezone.utc)


def uid():
    return str(uuid4())


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    email: Mapped[str | None] = mapped_column(String(320))
    name: Mapped[str] = mapped_column(String(100), default="")
    job_title: Mapped[str] = mapped_column(String(100), default="")
    onboarded: Mapped[bool] = mapped_column(default=False)
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Identity(Base):
    __tablename__ = "identities"
    __table_args__ = (UniqueConstraint("provider", "issuer", "subject", name="uq_identity_subject"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    provider: Mapped[str] = mapped_column(String(20))
    issuer: Mapped[str] = mapped_column(String(250))
    subject: Mapped[str] = mapped_column(String(255))


class AuthTransaction(Base):
    __tablename__ = "auth_transactions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    provider: Mapped[str] = mapped_column(String(20))
    data: Mapped[dict] = mapped_column(JSON)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    consumed: Mapped[bool] = mapped_column(default=False)


class Session(Base):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Workspace(Base):
    __tablename__ = "workspaces"
    __table_args__ = (UniqueConstraint("creation_key", name="uq_workspace_creation_key"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(1000), default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now, server_default=func.now()
    )
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", name="fk_workspace_created_by"))
    creation_key: Mapped[str | None] = mapped_column(String(36))
    creation_fingerprint: Mapped[str | None] = mapped_column(String(64))


class PlatformAdmin(Base):
    __tablename__ = "platform_admins"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint("user_id", "workspace_id", name="uq_membership"),
        CheckConstraint(
            "role IN ('Workspace admin', 'Agent developer', 'Approver', 'Viewer')", name="ck_membership_role"
        ),
        CheckConstraint("status IN ('active', 'pending', 'denied', 'revoked')", name="ck_membership_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    role: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="active")


class WorkspaceInvitation(Base):
    __tablename__ = "workspace_invitations"
    __table_args__ = (
        CheckConstraint(
            "email_status IN ('not_configured', 'restricted', 'sending', 'accepted', 'failed', 'unknown')",
            name="ck_invitation_email_status",
        ),
        Index(
            "uq_pending_invitation",
            "workspace_id",
            "email",
            unique=True,
            postgresql_where=text("status = 'pending'"),
            sqlite_where=text("status = 'pending'"),
        ),
        CheckConstraint(
            "role IN ('Workspace admin', 'Agent developer', 'Approver', 'Viewer')", name="ck_invitation_role"
        ),
        CheckConstraint("status IN ('pending', 'accepted', 'revoked')", name="ck_invitation_status"),
    )
    email_status: Mapped[str] = mapped_column(
        String(30), default="not_configured", server_default="not_configured"
    )
    email_provider_id: Mapped[str | None] = mapped_column(String(100))
    email_error_code: Mapped[str | None] = mapped_column(String(40))
    email_attempt_key: Mapped[str | None] = mapped_column(String(36))
    email_payload: Mapped[dict | None] = mapped_column(JSON)
    email_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    role: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    invited_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str | None] = mapped_column(String(36))
    actor_id: Mapped[str | None] = mapped_column(String(36))
    action: Mapped[str] = mapped_column(String(60))
    resource: Mapped[str] = mapped_column(String(100), default="authentication")
    result: Mapped[str] = mapped_column(String(30))
    correlation_id: Mapped[str] = mapped_column(String(36), default=uid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    details: Mapped[dict | None] = mapped_column(JSON)
    __table_args__ = (
        Index("ix_audit_created_at", "created_at"),
        Index("ix_audit_workspace_time", "workspace_id", "created_at", "id"),
    )


class Agent(Base):
    __tablename__ = "agents"
    __table_args__ = (
        UniqueConstraint("workspace_id", "normalized_name", name="uq_agent_workspace_name"),
        UniqueConstraint("workspace_id", "request_key", name="uq_agent_creation_request"),
        CheckConstraint("kind IN ('native','external')", name="ck_agent_kind"),
        CheckConstraint("risk IN ('low','medium','high')", name="ck_agent_risk"),
        CheckConstraint(
            "(kind='native' AND lifecycle IN ('draft','archived')) OR (kind='external' AND lifecycle IN ('registered','archived'))",
            name="ck_agent_lifecycle",
        ),
        CheckConstraint("revision >= 1 AND latest_version >= 0", name="ck_agent_revision"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(100))
    normalized_name: Mapped[str] = mapped_column(String(400))
    description: Mapped[str] = mapped_column(String(1000), default="")
    kind: Mapped[str] = mapped_column(String(20))
    risk: Mapped[str] = mapped_column(String(20))
    lifecycle: Mapped[str] = mapped_column(String(20))
    tags: Mapped[list] = mapped_column(JSON)
    configuration: Mapped[dict] = mapped_column(JSON)
    revision: Mapped[int] = mapped_column(default=1)
    latest_version: Mapped[int] = mapped_column(default=0)
    request_key: Mapped[str] = mapped_column(String(36))
    creation_fingerprint: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AgentVersion(Base):
    __tablename__ = "agent_versions"
    __table_args__ = (
        UniqueConstraint("agent_id", "number", name="uq_agent_version_number"),
        UniqueConstraint("agent_id", "request_key", name="uq_agent_version_request"),
        CheckConstraint("number >= 1 AND schema_version IN (1,2)", name="ck_agent_version_number"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    number: Mapped[int] = mapped_column()
    schema_version: Mapped[int] = mapped_column(default=1)
    snapshot: Mapped[dict] = mapped_column(JSON)
    note: Mapped[str] = mapped_column(String(500), default="")
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    request_key: Mapped[str] = mapped_column(String(36))
    request_fingerprint: Mapped[str] = mapped_column(String(64))


class ModelConnection(Base):
    __tablename__ = "model_connections"
    __table_args__ = (
        UniqueConstraint("workspace_id", "normalized_name", name="uq_model_workspace_name"),
        UniqueConstraint("workspace_id", "request_key", name="uq_model_creation_request"),
        CheckConstraint("revision >= 1", name="ck_model_revision"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(100))
    normalized_name: Mapped[str] = mapped_column(String(400))
    endpoint: Mapped[str] = mapped_column(String(255))
    deployment: Mapped[str] = mapped_column(String(128))
    model_label: Mapped[str] = mapped_column(String(100), default="")
    credential_reference: Mapped[str] = mapped_column(String(80), default="")
    enabled: Mapped[bool] = mapped_column(default=True)
    revision: Mapped[int] = mapped_column(default=1)
    request_key: Mapped[str] = mapped_column(String(36))
    creation_fingerprint: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PlaygroundSession(Base):
    __tablename__ = "playground_sessions"
    __table_args__ = (
        UniqueConstraint("workspace_id", "user_id", "request_key", name="uq_playground_session_request"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"))
    model_id: Mapped[str] = mapped_column(ForeignKey("model_connections.id"))
    title: Mapped[str] = mapped_column(String(120))
    knowledge_count: Mapped[int] = mapped_column(default=0, server_default="0")
    configuration: Mapped[dict] = mapped_column(JSON)
    request_key: Mapped[str] = mapped_column(String(36))
    creation_fingerprint: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PlaygroundRun(Base):
    __tablename__ = "playground_runs"
    __table_args__ = (
        UniqueConstraint("session_id", "request_key", name="uq_playground_run_request"),
        UniqueConstraint("session_id", "sequence", name="uq_playground_run_sequence"),
        Index("ix_playground_runs_owner_time", "workspace_id", "user_id", "started_at", "id"),
        CheckConstraint(
            "status IN ('running','completed','failed','cancelled','interrupted')",
            name="ck_playground_run_status",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    session_id: Mapped[str] = mapped_column(ForeignKey("playground_sessions.id"), index=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    sequence: Mapped[int] = mapped_column()
    request_key: Mapped[str] = mapped_column(String(36))
    prompt: Mapped[str] = mapped_column(String(8000))
    output: Mapped[str] = mapped_column(String(32000), default="")
    usage: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="running")
    error_code: Mapped[str] = mapped_column(String(40), default="")
    cancel_requested: Mapped[bool] = mapped_column(default=False)
    duration_ms: Mapped[int | None] = mapped_column()
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    heartbeat_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Tool(Base):
    __tablename__ = "tools"
    __table_args__ = (
        UniqueConstraint("workspace_id", "normalized_name", name="uq_tool_workspace_name"),
        UniqueConstraint("workspace_id", "request_key", name="uq_tool_creation_request"),
        CheckConstraint("kind IN ('builtin','http','database','knowledge','mcp')", name="ck_tool_kind"),
        CheckConstraint("risk IN ('low','medium','high') AND version >= 1", name="ck_tool_risk_version"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(100))
    normalized_name: Mapped[str] = mapped_column(String(400))
    description: Mapped[str] = mapped_column(String(1000), default="")
    kind: Mapped[str] = mapped_column(String(20))
    risk: Mapped[str] = mapped_column(String(20))
    effect: Mapped[str] = mapped_column(String(20))
    enabled: Mapped[bool] = mapped_column(default=True)
    version: Mapped[int] = mapped_column(default=1)
    input_schema: Mapped[dict] = mapped_column(JSON)
    output_schema: Mapped[dict] = mapped_column(JSON)
    configuration: Mapped[dict] = mapped_column(JSON)
    request_key: Mapped[str] = mapped_column(String(36))
    creation_fingerprint: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ToolVersion(Base):
    __tablename__ = "tool_versions"
    __table_args__ = (UniqueConstraint("tool_id", "number", name="uq_tool_version_number"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    tool_id: Mapped[str] = mapped_column(ForeignKey("tools.id"), index=True)
    number: Mapped[int] = mapped_column()
    snapshot: Mapped[dict] = mapped_column(JSON)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ToolGrant(Base):
    __tablename__ = "tool_grants"
    __table_args__ = (
        UniqueConstraint("workspace_id", "tool_id", "agent_id", name="uq_tool_agent_grant"),
        CheckConstraint(
            "revision >= 1 AND tool_version >= 1 AND max_argument_bytes BETWEEN 128 AND 16384",
            name="ck_tool_grant_limits",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    tool_id: Mapped[str] = mapped_column(ForeignKey("tools.id"))
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"))
    tool_version: Mapped[int] = mapped_column()
    enabled: Mapped[bool] = mapped_column(default=True)
    max_argument_bytes: Mapped[int] = mapped_column(default=8192)
    revision: Mapped[int] = mapped_column(default=1)
    updated_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ToolTest(Base):
    __tablename__ = "tool_tests"
    __table_args__ = (
        UniqueConstraint("workspace_id", "user_id", "request_key", name="uq_tool_test_request"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    tool_id: Mapped[str] = mapped_column(ForeignKey("tools.id"))
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    tool_version: Mapped[int] = mapped_column()
    request_key: Mapped[str] = mapped_column(String(36))
    request_fingerprint: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class KnowledgeSource(Base):
    __tablename__ = "knowledge_sources"
    __table_args__ = (
        UniqueConstraint("workspace_id", "normalized_name", name="uq_knowledge_source_name"),
        UniqueConstraint("workspace_id", "request_key", name="uq_knowledge_source_request"),
        CheckConstraint("revision >= 1", name="ck_knowledge_source_revision"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(100))
    normalized_name: Mapped[str] = mapped_column(String(400))
    description: Mapped[str] = mapped_column(String(1000), default="")
    enabled: Mapped[bool] = mapped_column(default=True)
    revision: Mapped[int] = mapped_column(default=1)
    request_key: Mapped[str] = mapped_column(String(36))
    fingerprint: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class KnowledgeGrant(Base):
    __tablename__ = "knowledge_grants"
    __table_args__ = (
        UniqueConstraint("source_id", "user_id", name="uq_knowledge_grant"),
        CheckConstraint("access IN ('reader','contributor') AND revision >= 1", name="ck_knowledge_grant"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    source_id: Mapped[str] = mapped_column(ForeignKey("knowledge_sources.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    access: Mapped[str] = mapped_column(String(20))
    enabled: Mapped[bool] = mapped_column(default=True)
    revision: Mapped[int] = mapped_column(default=1)
    updated_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"
    __table_args__ = (
        UniqueConstraint("source_id", "normalized_filename", name="uq_knowledge_filename"),
        CheckConstraint(
            "latest_revision >= 0 AND current_revision >= 0", name="ck_knowledge_document_revision"
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    source_id: Mapped[str] = mapped_column(ForeignKey("knowledge_sources.id"), index=True)
    filename: Mapped[str] = mapped_column(String(180))
    normalized_filename: Mapped[str] = mapped_column(String(720))
    current_revision: Mapped[int] = mapped_column(default=0)
    latest_revision: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class KnowledgeRevision(Base):
    __tablename__ = "knowledge_revisions"
    __table_args__ = (
        UniqueConstraint("document_id", "number", name="uq_knowledge_document_revision"),
        CheckConstraint("number >= 1 AND byte_size BETWEEN 1 AND 262144", name="ck_knowledge_revision_size"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    document_id: Mapped[str] = mapped_column(ForeignKey("knowledge_documents.id"), index=True)
    number: Mapped[int] = mapped_column()
    content: Mapped[str] = mapped_column(Text)
    byte_size: Mapped[int] = mapped_column()
    content_sha256: Mapped[str] = mapped_column(String(64))
    processor_version: Mapped[str] = mapped_column(String(30), default="utf8-text-v1")
    chunker_version: Mapped[str] = mapped_column(String(30), default="text-boundary-2000-v1")
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        UniqueConstraint("revision_id", "ordinal", name="uq_knowledge_chunk"),
        CheckConstraint(
            "ordinal >= 0 AND start_char >= 0 AND end_char > start_char", name="ck_knowledge_chunk_offsets"
        ),
        Index(
            "ix_knowledge_chunks_search",
            func.to_tsvector(literal_column("'simple'::regconfig"), literal_column("content")),
            postgresql_using="gin",
        ).ddl_if(dialect="postgresql"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    revision_id: Mapped[str] = mapped_column(ForeignKey("knowledge_revisions.id"), index=True)
    ordinal: Mapped[int] = mapped_column()
    start_char: Mapped[int] = mapped_column()
    end_char: Mapped[int] = mapped_column()
    content: Mapped[str] = mapped_column(Text)


class KnowledgeIngestion(Base):
    __tablename__ = "knowledge_ingestions"
    __table_args__ = (
        UniqueConstraint("source_id", "user_id", "request_key", name="uq_knowledge_ingestion_request"),
        UniqueConstraint("revision_id", name="uq_knowledge_ingestion_revision"),
        CheckConstraint(
            "status IN ('processing','succeeded','failed')", name="ck_knowledge_ingestion_status"
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    source_id: Mapped[str] = mapped_column(ForeignKey("knowledge_sources.id"), index=True)
    revision_id: Mapped[str] = mapped_column(ForeignKey("knowledge_revisions.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    request_key: Mapped[str] = mapped_column(String(36))
    fingerprint: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="processing")
    error_code: Mapped[str | None] = mapped_column(String(40))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentKnowledgeGrant(Base):
    __tablename__ = "agent_knowledge_grants"
    __table_args__ = (
        UniqueConstraint("agent_id", "source_id", name="uq_agent_knowledge_grant"),
        CheckConstraint("revision >= 1", name="ck_agent_knowledge_revision"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("knowledge_sources.id"))
    enabled: Mapped[bool] = mapped_column(default=True)
    revision: Mapped[int] = mapped_column(default=1)
    updated_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class KnowledgeSessionSource(Base):
    __tablename__ = "knowledge_session_sources"
    __table_args__ = (
        UniqueConstraint("session_id", "source_id", name="uq_knowledge_session_source"),
        CheckConstraint("grant_revision >= 1", name="ck_knowledge_session_grant_revision"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    session_id: Mapped[str] = mapped_column(ForeignKey("playground_sessions.id"), index=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("knowledge_sources.id"))
    grant_id: Mapped[str] = mapped_column(ForeignKey("agent_knowledge_grants.id"))
    grant_revision: Mapped[int] = mapped_column()


class KnowledgeSessionRevision(Base):
    __tablename__ = "knowledge_session_revisions"
    __table_args__ = (UniqueConstraint("binding_id", "revision_id", name="uq_knowledge_session_revision"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    binding_id: Mapped[str] = mapped_column(ForeignKey("knowledge_session_sources.id"), index=True)
    revision_id: Mapped[str] = mapped_column(ForeignKey("knowledge_revisions.id"))


class KnowledgeRunEvidence(Base):
    __tablename__ = "knowledge_run_evidence"
    __table_args__ = (
        UniqueConstraint("run_id", "label", name="uq_knowledge_run_label"),
        UniqueConstraint("run_id", "chunk_id", name="uq_knowledge_run_chunk"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    run_id: Mapped[str] = mapped_column(ForeignKey("playground_runs.id"), index=True)
    chunk_id: Mapped[str] = mapped_column(ForeignKey("knowledge_chunks.id"))
    label: Mapped[str] = mapped_column(String(3))
    score: Mapped[float] = mapped_column()


class ApprovalProposal(Base):
    __tablename__ = "approval_proposals"
    __table_args__ = (
        UniqueConstraint("workspace_id", "requester_id", "request_key", name="uq_approval_proposal_request"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    requester_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"))
    agent_revision: Mapped[int] = mapped_column()
    agent_name: Mapped[str] = mapped_column(String(100))
    tool_id: Mapped[str] = mapped_column(ForeignKey("tools.id"))
    tool_version_id: Mapped[str] = mapped_column(ForeignKey("tool_versions.id"))
    tool_version: Mapped[int] = mapped_column()
    tool_name: Mapped[str] = mapped_column(String(100))
    grant_id: Mapped[str] = mapped_column(ForeignKey("tool_grants.id"))
    grant_revision: Mapped[int] = mapped_column()
    max_argument_bytes: Mapped[int] = mapped_column()
    arguments: Mapped[dict] = mapped_column(JSON)
    policy_version: Mapped[str] = mapped_column(String(40))
    action_fingerprint: Mapped[str] = mapped_column(String(64))
    creation_fingerprint: Mapped[str] = mapped_column(String(64))
    request_key: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ApprovalDecision(Base):
    __tablename__ = "approval_decisions"
    __table_args__ = (
        UniqueConstraint("proposal_id", name="uq_approval_decision"),
        CheckConstraint("decision IN ('approve','reject')", name="ck_approval_decision"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    proposal_id: Mapped[str] = mapped_column(ForeignKey("approval_proposals.id"))
    reviewer_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    decision: Mapped[str] = mapped_column(String(10))
    reason: Mapped[str] = mapped_column(String(500), default="")
    request_key: Mapped[str] = mapped_column(String(36))
    fingerprint: Mapped[str] = mapped_column(String(64))
    action_fingerprint: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ApprovalProgress(Base):
    __tablename__ = "approval_progress"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','approved','rejected','expired','cancelled','invalidated','completed','failed') AND revision >= 1",
            name="ck_approval_progress",
        ),
    )
    proposal_id: Mapped[str] = mapped_column(ForeignKey("approval_proposals.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    revision: Mapped[int] = mapped_column(default=1)
    decision_id: Mapped[str | None] = mapped_column(ForeignKey("approval_decisions.id"))
    resume_request_key: Mapped[str | None] = mapped_column(String(36))
    resume_fingerprint: Mapped[str | None] = mapped_column(String(64))
    result: Mapped[dict | None] = mapped_column(JSON)
    error_code: Mapped[str | None] = mapped_column(String(40))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
