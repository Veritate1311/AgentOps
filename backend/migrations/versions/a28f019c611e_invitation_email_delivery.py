"""Durable invitation email attempt and safe retry metadata."""

from alembic import op
import sqlalchemy as sa

revision = "a28f019c611e"
down_revision = "92c4e19d001a"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "workspace_invitations",
        sa.Column("email_status", sa.String(30), server_default="not_configured", nullable=False),
    )
    for name, length in [("email_provider_id", 100), ("email_error_code", 40), ("email_attempt_key", 36)]:
        op.add_column("workspace_invitations", sa.Column(name, sa.String(length)))
    op.add_column("workspace_invitations", sa.Column("email_payload", sa.JSON()))
    for name in ["email_started_at", "email_last_attempt_at"]:
        op.add_column("workspace_invitations", sa.Column(name, sa.DateTime(timezone=True)))
    op.create_check_constraint(
        "ck_invitation_email_status",
        "workspace_invitations",
        "email_status IN ('not_configured', 'restricted', 'sending', 'accepted', 'failed', 'unknown')",
    )


def downgrade():
    op.drop_constraint("ck_invitation_email_status", "workspace_invitations", type_="check")
    for name in [
        "email_last_attempt_at",
        "email_started_at",
        "email_payload",
        "email_attempt_key",
        "email_error_code",
        "email_provider_id",
        "email_status",
    ]:
        op.drop_column("workspace_invitations", name)
