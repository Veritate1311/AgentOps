"""Explicit tenant attribution for workspace audit evidence."""

from alembic import op
import sqlalchemy as sa

revision = "c385a1d2927b"
down_revision = "a28f019c611e"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("audit_events", sa.Column("workspace_id", sa.String(36)))
    op.create_index("ix_audit_workspace_time", "audit_events", ["workspace_id", "created_at", "id"])
    # Only unambiguous historical records are attributed. Global/auth-only events remain unscoped.
    op.execute("""UPDATE audit_events SET workspace_id = resource
        WHERE resource IN (SELECT id FROM workspaces)
        AND (action LIKE 'workspace.%' OR action LIKE 'membership.%'
             OR action LIKE 'invitation.%' OR action = 'auth.workspace_access')""")


def downgrade():
    op.drop_index("ix_audit_workspace_time", table_name="audit_events")
    op.drop_column("audit_events", "workspace_id")
