"""Index private native run history by owner and time."""

from alembic import op

revision = "a71045d9b453"
down_revision = "f60934c8a342"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
        "ix_playground_runs_owner_time", "playground_runs", ["workspace_id", "user_id", "started_at", "id"]
    )


def downgrade():
    op.drop_index("ix_playground_runs_owner_time", table_name="playground_runs")
