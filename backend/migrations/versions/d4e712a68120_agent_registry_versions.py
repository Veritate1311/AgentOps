"""Workspace agent registry and immutable configuration snapshots."""

from alembic import op
import sqlalchemy as sa

revision = "d4e712a68120"
down_revision = "c385a1d2927b"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "agents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workspace_id", sa.String(36), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        *[
            sa.Column(n, sa.String(size), nullable=False)
            for n, size in [
                ("name", 100),
                ("normalized_name", 400),
                ("description", 1000),
                ("kind", 20),
                ("risk", 20),
                ("lifecycle", 20),
                ("request_key", 36),
                ("creation_fingerprint", 64),
            ]
        ],
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("configuration", sa.JSON(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("latest_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "normalized_name", name="uq_agent_workspace_name"),
        sa.UniqueConstraint("workspace_id", "request_key", name="uq_agent_creation_request"),
        sa.CheckConstraint("kind IN ('native','external')", name="ck_agent_kind"),
        sa.CheckConstraint("risk IN ('low','medium','high')", name="ck_agent_risk"),
        sa.CheckConstraint(
            "(kind='native' AND lifecycle IN ('draft','archived')) OR (kind='external' AND lifecycle IN ('registered','archived'))",
            name="ck_agent_lifecycle",
        ),
        sa.CheckConstraint("revision >= 1 AND latest_version >= 0", name="ck_agent_revision"),
    )
    op.create_index("ix_agents_workspace_id", "agents", ["workspace_id"])
    op.create_table(
        "agent_versions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("agent_id", sa.String(36), sa.ForeignKey("agents.id"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("note", sa.String(500), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_key", sa.String(36), nullable=False),
        sa.Column("request_fingerprint", sa.String(64), nullable=False),
        sa.UniqueConstraint("agent_id", "number", name="uq_agent_version_number"),
        sa.UniqueConstraint("agent_id", "request_key", name="uq_agent_version_request"),
        sa.CheckConstraint("number >= 1 AND schema_version = 1", name="ck_agent_version_number"),
    )
    op.create_index("ix_agent_versions_agent_id", "agent_versions", ["agent_id"])
    op.execute("""CREATE FUNCTION agent_version_no_update() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'Agent version snapshots cannot be updated'; END $$""")
    op.execute(
        "CREATE TRIGGER agent_version_no_update BEFORE UPDATE ON agent_versions FOR EACH ROW EXECUTE FUNCTION agent_version_no_update()"
    )


def downgrade():
    op.drop_table("agent_versions")
    op.execute("DROP FUNCTION agent_version_no_update()")
    op.drop_table("agents")
