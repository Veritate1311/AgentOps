"""Versioned tool catalog, native agent grants and read-only built-in tests."""

from alembic import op
import sqlalchemy as sa

revision = "b82156eac564"
down_revision = "a71045d9b453"
branch_labels = None
depends_on = None


def fk(name, target):
    return sa.Column(name, sa.String(36), sa.ForeignKey(target), nullable=False)


def upgrade():
    op.create_table(
        "tools",
        sa.Column("id", sa.String(36), primary_key=True),
        fk("workspace_id", "workspaces.id"),
        fk("owner_id", "users.id"),
        fk("created_by", "users.id"),
        *[
            sa.Column(n, sa.String(s), nullable=False)
            for n, s in [
                ("name", 100),
                ("normalized_name", 400),
                ("description", 1000),
                ("kind", 20),
                ("risk", 20),
                ("effect", 20),
                ("request_key", 36),
                ("creation_fingerprint", 64),
            ]
        ],
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        *[
            sa.Column(n, sa.JSON(), nullable=False)
            for n in ["input_schema", "output_schema", "configuration"]
        ],
        *[sa.Column(n, sa.DateTime(timezone=True), nullable=False) for n in ["created_at", "updated_at"]],
        sa.UniqueConstraint("workspace_id", "normalized_name", name="uq_tool_workspace_name"),
        sa.UniqueConstraint("workspace_id", "request_key", name="uq_tool_creation_request"),
        sa.CheckConstraint("kind IN ('builtin','http','database','knowledge','mcp')", name="ck_tool_kind"),
        sa.CheckConstraint("risk IN ('low','medium','high') AND version >= 1", name="ck_tool_risk_version"),
    )
    op.create_index("ix_tools_workspace_id", "tools", ["workspace_id"])
    op.create_table(
        "tool_versions",
        sa.Column("id", sa.String(36), primary_key=True),
        fk("tool_id", "tools.id"),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        fk("created_by", "users.id"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tool_id", "number", name="uq_tool_version_number"),
    )
    op.create_index("ix_tool_versions_tool_id", "tool_versions", ["tool_id"])
    op.execute(
        "CREATE FUNCTION tool_version_no_update() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Tool snapshots cannot be updated'; END $$"
    )
    op.execute(
        "CREATE TRIGGER tool_version_no_update BEFORE UPDATE ON tool_versions FOR EACH ROW EXECUTE FUNCTION tool_version_no_update()"
    )
    op.create_table(
        "tool_grants",
        sa.Column("id", sa.String(36), primary_key=True),
        fk("workspace_id", "workspaces.id"),
        fk("tool_id", "tools.id"),
        fk("agent_id", "agents.id"),
        sa.Column("tool_version", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("max_argument_bytes", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        fk("updated_by", "users.id"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "tool_id", "agent_id", name="uq_tool_agent_grant"),
        sa.CheckConstraint(
            "revision >= 1 AND tool_version >= 1 AND max_argument_bytes BETWEEN 128 AND 16384",
            name="ck_tool_grant_limits",
        ),
    )
    op.create_index("ix_tool_grants_workspace_id", "tool_grants", ["workspace_id"])
    op.create_table(
        "tool_tests",
        sa.Column("id", sa.String(36), primary_key=True),
        fk("workspace_id", "workspaces.id"),
        fk("tool_id", "tools.id"),
        fk("agent_id", "agents.id"),
        fk("user_id", "users.id"),
        sa.Column("tool_version", sa.Integer(), nullable=False),
        sa.Column("request_key", sa.String(36), nullable=False),
        sa.Column("request_fingerprint", sa.String(64), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "user_id", "request_key", name="uq_tool_test_request"),
    )
    op.create_index("ix_tool_tests_workspace_id", "tool_tests", ["workspace_id"])


def downgrade():
    op.drop_table("tool_tests")
    op.drop_table("tool_grants")
    op.drop_table("tool_versions")
    op.execute("DROP FUNCTION tool_version_no_update()")
    op.drop_table("tools")
