"""Persist private Playground sessions and bounded native runs."""

from alembic import op
import sqlalchemy as sa

revision = "f60934c8a342"
down_revision = "e5f823b79231"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "playground_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        *[
            sa.Column(name, sa.String(36), sa.ForeignKey(target), nullable=False)
            for name, target in [
                ("workspace_id", "workspaces.id"),
                ("user_id", "users.id"),
                ("agent_id", "agents.id"),
                ("model_id", "model_connections.id"),
            ]
        ],
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("configuration", sa.JSON(), nullable=False),
        sa.Column("request_key", sa.String(36), nullable=False),
        sa.Column("creation_fingerprint", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "user_id", "request_key", name="uq_playground_session_request"),
    )
    op.create_index("ix_playground_sessions_workspace_id", "playground_sessions", ["workspace_id"])
    op.create_table(
        "playground_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        *[
            sa.Column(name, sa.String(36), sa.ForeignKey(target), nullable=False)
            for name, target in [
                ("session_id", "playground_sessions.id"),
                ("workspace_id", "workspaces.id"),
                ("user_id", "users.id"),
            ]
        ],
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("request_key", sa.String(36), nullable=False),
        sa.Column("prompt", sa.String(8000), nullable=False),
        sa.Column("output", sa.String(32000), nullable=False),
        sa.Column("usage", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error_code", sa.String(40), nullable=False),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        *[
            sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)
            for name, nullable in [("started_at", False), ("heartbeat_at", False), ("finished_at", True)]
        ],
        sa.UniqueConstraint("session_id", "request_key", name="uq_playground_run_request"),
        sa.UniqueConstraint("session_id", "sequence", name="uq_playground_run_sequence"),
        sa.CheckConstraint(
            "status IN ('running','completed','failed','cancelled','interrupted')",
            name="ck_playground_run_status",
        ),
    )
    op.create_index("ix_playground_runs_session_id", "playground_runs", ["session_id"])
    op.create_index("ix_playground_runs_workspace_id", "playground_runs", ["workspace_id"])


def downgrade():
    op.drop_table("playground_runs")
    op.drop_table("playground_sessions")
