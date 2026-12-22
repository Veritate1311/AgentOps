"""Explicit agent grants, immutable session corpus and retrieval evidence."""

from alembic import op
import sqlalchemy as sa

revision = "da43780ce786"
down_revision = "c93267fbd675"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_agent_version_number", "agent_versions", type_="check")
    op.create_check_constraint(
        "ck_agent_version_number", "agent_versions", "number >= 1 AND schema_version IN (1,2)"
    )
    op.add_column(
        "playground_sessions", sa.Column("knowledge_count", sa.Integer(), nullable=False, server_default="0")
    )
    op.create_table(
        "agent_knowledge_grants",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("agent_id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.String(length=36), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("revision >= 1", name="ck_agent_knowledge_revision"),
        sa.ForeignKeyConstraint(
            ["agent_id"],
            ["agents.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["knowledge_sources.id"],
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("agent_id", "source_id", name="uq_agent_knowledge_grant"),
    )
    op.create_index(
        op.f("ix_agent_knowledge_grants_agent_id"), "agent_knowledge_grants", ["agent_id"], unique=False
    )
    op.create_index(
        op.f("ix_agent_knowledge_grants_workspace_id"),
        "agent_knowledge_grants",
        ["workspace_id"],
        unique=False,
    )
    op.create_table(
        "knowledge_session_sources",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("session_id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("grant_id", sa.String(length=36), nullable=False),
        sa.Column("grant_revision", sa.Integer(), nullable=False),
        sa.CheckConstraint("grant_revision >= 1", name="ck_knowledge_session_grant_revision"),
        sa.ForeignKeyConstraint(
            ["grant_id"],
            ["agent_knowledge_grants.id"],
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["playground_sessions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["knowledge_sources.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", "source_id", name="uq_knowledge_session_source"),
    )
    op.create_index(
        op.f("ix_knowledge_session_sources_session_id"),
        "knowledge_session_sources",
        ["session_id"],
        unique=False,
    )
    op.create_table(
        "knowledge_session_revisions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("binding_id", sa.String(length=36), nullable=False),
        sa.Column("revision_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["binding_id"],
            ["knowledge_session_sources.id"],
        ),
        sa.ForeignKeyConstraint(
            ["revision_id"],
            ["knowledge_revisions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("binding_id", "revision_id", name="uq_knowledge_session_revision"),
    )
    op.create_index(
        op.f("ix_knowledge_session_revisions_binding_id"),
        "knowledge_session_revisions",
        ["binding_id"],
        unique=False,
    )
    op.create_table(
        "knowledge_run_evidence",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("chunk_id", sa.String(length=36), nullable=False),
        sa.Column("label", sa.String(length=3), nullable=False),
        sa.Column("score", sa.Double(), nullable=False),
        sa.ForeignKeyConstraint(
            ["chunk_id"],
            ["knowledge_chunks.id"],
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["playground_runs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "chunk_id", name="uq_knowledge_run_chunk"),
        sa.UniqueConstraint("run_id", "label", name="uq_knowledge_run_label"),
    )
    op.create_index(
        op.f("ix_knowledge_run_evidence_run_id"), "knowledge_run_evidence", ["run_id"], unique=False
    )
    op.execute(
        "CREATE FUNCTION knowledge_rag_no_mutation() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Knowledge corpus and evidence are immutable'; END $$"
    )
    for table in ("knowledge_session_sources", "knowledge_session_revisions", "knowledge_run_evidence"):
        op.execute(
            f"CREATE TRIGGER knowledge_rag_no_mutation BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION knowledge_rag_no_mutation()"
        )


def downgrade():
    # Old application versions cannot enforce RAG history permissions. Refuse unsafe rollback.
    used = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT EXISTS(SELECT 1 FROM playground_sessions WHERE knowledge_count > 0) OR EXISTS(SELECT 1 FROM agent_versions WHERE schema_version=2) OR EXISTS(SELECT 1 FROM agents WHERE json_array_length(COALESCE(configuration->'knowledge_sources', '[]'::json)) > 0)"
            )
        )
        .scalar_one()
    )
    if used:
        raise RuntimeError(
            "RAG session/version/binding data exists; restore a compatible backup rather than downgrade away its access controls"
        )
    op.drop_index(op.f("ix_knowledge_run_evidence_run_id"), table_name="knowledge_run_evidence")
    op.drop_table("knowledge_run_evidence")
    op.drop_index(op.f("ix_knowledge_session_revisions_binding_id"), table_name="knowledge_session_revisions")
    op.drop_table("knowledge_session_revisions")
    op.drop_index(op.f("ix_knowledge_session_sources_session_id"), table_name="knowledge_session_sources")
    op.drop_table("knowledge_session_sources")
    op.drop_index(op.f("ix_agent_knowledge_grants_workspace_id"), table_name="agent_knowledge_grants")
    op.drop_index(op.f("ix_agent_knowledge_grants_agent_id"), table_name="agent_knowledge_grants")
    op.drop_table("agent_knowledge_grants")
    op.drop_column("playground_sessions", "knowledge_count")
    op.drop_constraint("ck_agent_version_number", "agent_versions", type_="check")
    op.create_check_constraint(
        "ck_agent_version_number", "agent_versions", "number >= 1 AND schema_version = 1"
    )
    op.execute("DROP FUNCTION knowledge_rag_no_mutation()")
