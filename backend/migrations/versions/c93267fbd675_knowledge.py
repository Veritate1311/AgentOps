"""Source-authorized knowledge ingestion and PostgreSQL lexical retrieval."""

from alembic import op
import sqlalchemy as sa

revision = "c93267fbd675"
down_revision = "b82156eac564"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "knowledge_sources",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("normalized_name", sa.String(length=400), nullable=False),
        sa.Column("description", sa.String(length=1000), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("request_key", sa.String(length=36), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("revision >= 1", name="ck_knowledge_source_revision"),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "normalized_name", name="uq_knowledge_source_name"),
        sa.UniqueConstraint("workspace_id", "request_key", name="uq_knowledge_source_request"),
    )
    op.create_index(
        op.f("ix_knowledge_sources_workspace_id"), "knowledge_sources", ["workspace_id"], unique=False
    )
    op.create_table(
        "knowledge_documents",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("filename", sa.String(length=180), nullable=False),
        sa.Column("normalized_filename", sa.String(length=720), nullable=False),
        sa.Column("current_revision", sa.Integer(), nullable=False),
        sa.Column("latest_revision", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "latest_revision >= 0 AND current_revision >= 0", name="ck_knowledge_document_revision"
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["knowledge_sources.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_id", "normalized_filename", name="uq_knowledge_filename"),
    )
    op.create_index(
        op.f("ix_knowledge_documents_source_id"), "knowledge_documents", ["source_id"], unique=False
    )
    op.create_table(
        "knowledge_grants",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("access", sa.String(length=20), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.String(length=36), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("access IN ('reader','contributor') AND revision >= 1", name="ck_knowledge_grant"),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["knowledge_sources.id"],
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_id", "user_id", name="uq_knowledge_grant"),
    )
    op.create_index(op.f("ix_knowledge_grants_source_id"), "knowledge_grants", ["source_id"], unique=False)
    op.create_table(
        "knowledge_revisions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("processor_version", sa.String(length=30), nullable=False),
        sa.Column("chunker_version", sa.String(length=30), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "number >= 1 AND byte_size BETWEEN 1 AND 262144", name="ck_knowledge_revision_size"
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["knowledge_documents.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_id", "number", name="uq_knowledge_document_revision"),
    )
    op.create_index(
        op.f("ix_knowledge_revisions_document_id"), "knowledge_revisions", ["document_id"], unique=False
    )
    op.create_table(
        "knowledge_chunks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("revision_id", sa.String(length=36), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("start_char", sa.Integer(), nullable=False),
        sa.Column("end_char", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "ordinal >= 0 AND start_char >= 0 AND end_char > start_char", name="ck_knowledge_chunk_offsets"
        ),
        sa.ForeignKeyConstraint(
            ["revision_id"],
            ["knowledge_revisions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("revision_id", "ordinal", name="uq_knowledge_chunk"),
    )
    op.create_index(
        op.f("ix_knowledge_chunks_revision_id"), "knowledge_chunks", ["revision_id"], unique=False
    )
    op.create_table(
        "knowledge_ingestions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("revision_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("request_key", sa.String(length=36), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("error_code", sa.String(length=40), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('processing','succeeded','failed')", name="ck_knowledge_ingestion_status"
        ),
        sa.ForeignKeyConstraint(
            ["revision_id"],
            ["knowledge_revisions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["knowledge_sources.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("revision_id", name="uq_knowledge_ingestion_revision"),
        sa.UniqueConstraint("source_id", "user_id", "request_key", name="uq_knowledge_ingestion_request"),
    )
    op.create_index(
        op.f("ix_knowledge_ingestions_source_id"), "knowledge_ingestions", ["source_id"], unique=False
    )
    op.create_index(
        "ix_knowledge_chunks_search",
        "knowledge_chunks",
        [sa.text("to_tsvector('simple'::regconfig, content)")],
        postgresql_using="gin",
    )
    op.execute(
        "CREATE FUNCTION knowledge_no_mutation() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Knowledge snapshots cannot be changed'; END $$"
    )
    for table in ("knowledge_revisions", "knowledge_chunks"):
        op.execute(
            f"CREATE TRIGGER knowledge_no_mutation BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION knowledge_no_mutation()"
        )


def downgrade():
    op.drop_index(op.f("ix_knowledge_ingestions_source_id"), table_name="knowledge_ingestions")
    op.drop_table("knowledge_ingestions")
    op.drop_index(op.f("ix_knowledge_chunks_revision_id"), table_name="knowledge_chunks")
    op.drop_table("knowledge_chunks")
    op.drop_index(op.f("ix_knowledge_revisions_document_id"), table_name="knowledge_revisions")
    op.drop_table("knowledge_revisions")
    op.drop_index(op.f("ix_knowledge_grants_source_id"), table_name="knowledge_grants")
    op.drop_table("knowledge_grants")
    op.drop_index(op.f("ix_knowledge_documents_source_id"), table_name="knowledge_documents")
    op.drop_table("knowledge_documents")
    op.drop_index(op.f("ix_knowledge_sources_workspace_id"), table_name="knowledge_sources")
    op.drop_table("knowledge_sources")
    op.execute("DROP FUNCTION knowledge_no_mutation()")
