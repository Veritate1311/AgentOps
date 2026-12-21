"""Workspace model connection catalog, without provider credentials."""

from alembic import op
import sqlalchemy as sa

revision = "e5f823b79231"
down_revision = "d4e712a68120"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "model_connections",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workspace_id", sa.String(36), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        *[
            sa.Column(name, sa.String(size), nullable=False)
            for name, size in [
                ("name", 100),
                ("normalized_name", 400),
                ("endpoint", 255),
                ("deployment", 128),
                ("model_label", 100),
                ("credential_reference", 80),
                ("request_key", 36),
                ("creation_fingerprint", 64),
            ]
        ],
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "normalized_name", name="uq_model_workspace_name"),
        sa.UniqueConstraint("workspace_id", "request_key", name="uq_model_creation_request"),
        sa.CheckConstraint("revision >= 1", name="ck_model_revision"),
    )
    op.create_index("ix_model_connections_workspace_id", "model_connections", ["workspace_id"])


def downgrade():
    op.drop_table("model_connections")
