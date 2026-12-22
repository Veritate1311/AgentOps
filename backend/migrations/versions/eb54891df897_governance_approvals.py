"""Durable exact-action approvals, immutable proposals and reviewer decisions."""

from alembic import op
import sqlalchemy as sa

revision = "eb54891df897"
down_revision = "da43780ce786"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "approval_proposals",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=False),
        sa.Column("requester_id", sa.String(length=36), nullable=False),
        sa.Column("agent_id", sa.String(length=36), nullable=False),
        sa.Column("agent_revision", sa.Integer(), nullable=False),
        sa.Column("agent_name", sa.String(length=100), nullable=False),
        sa.Column("tool_id", sa.String(length=36), nullable=False),
        sa.Column("tool_version_id", sa.String(length=36), nullable=False),
        sa.Column("tool_version", sa.Integer(), nullable=False),
        sa.Column("tool_name", sa.String(length=100), nullable=False),
        sa.Column("grant_id", sa.String(length=36), nullable=False),
        sa.Column("grant_revision", sa.Integer(), nullable=False),
        sa.Column("max_argument_bytes", sa.Integer(), nullable=False),
        sa.Column("arguments", sa.JSON(), nullable=False),
        sa.Column("policy_version", sa.String(length=40), nullable=False),
        sa.Column("action_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("creation_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("request_key", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["agent_id"],
            ["agents.id"],
        ),
        sa.ForeignKeyConstraint(
            ["grant_id"],
            ["tool_grants.id"],
        ),
        sa.ForeignKeyConstraint(
            ["requester_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["tool_id"],
            ["tools.id"],
        ),
        sa.ForeignKeyConstraint(
            ["tool_version_id"],
            ["tool_versions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id", "requester_id", "request_key", name="uq_approval_proposal_request"
        ),
    )
    op.create_index(
        op.f("ix_approval_proposals_workspace_id"), "approval_proposals", ["workspace_id"], unique=False
    )
    op.create_table(
        "approval_decisions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("proposal_id", sa.String(length=36), nullable=False),
        sa.Column("reviewer_id", sa.String(length=36), nullable=False),
        sa.Column("decision", sa.String(length=10), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("request_key", sa.String(length=36), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("action_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("decision IN ('approve','reject')", name="ck_approval_decision"),
        sa.ForeignKeyConstraint(
            ["proposal_id"],
            ["approval_proposals.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("proposal_id", name="uq_approval_decision"),
    )
    op.create_table(
        "approval_progress",
        sa.Column("proposal_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("decision_id", sa.String(length=36), nullable=True),
        sa.Column("resume_request_key", sa.String(length=36), nullable=True),
        sa.Column("resume_fingerprint", sa.String(length=64), nullable=True),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("error_code", sa.String(length=40), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending','approved','rejected','expired','cancelled','invalidated','completed','failed') AND revision >= 1",
            name="ck_approval_progress",
        ),
        sa.ForeignKeyConstraint(
            ["decision_id"],
            ["approval_decisions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["proposal_id"],
            ["approval_proposals.id"],
        ),
        sa.PrimaryKeyConstraint("proposal_id"),
    )
    op.execute(
        "CREATE FUNCTION approval_no_mutation() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Approval proposal and decision snapshots are immutable'; END $$"
    )
    for table in ("approval_proposals", "approval_decisions"):
        op.execute(
            f"CREATE TRIGGER approval_no_mutation BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION approval_no_mutation()"
        )


def downgrade():
    if op.get_bind().execute(sa.text("SELECT EXISTS(SELECT 1 FROM approval_proposals)")).scalar_one():
        raise RuntimeError(
            "Approval history exists; restore a compatible backup instead of dropping its immutable evidence"
        )
    op.drop_table("approval_progress")
    op.drop_table("approval_decisions")
    op.drop_index(op.f("ix_approval_proposals_workspace_id"), table_name="approval_proposals")
    op.drop_table("approval_proposals")
    op.execute("DROP FUNCTION approval_no_mutation()")
