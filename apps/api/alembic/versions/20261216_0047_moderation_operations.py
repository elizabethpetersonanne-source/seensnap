"""Story reports and an accountable operator moderation log.

Revision ID: 20261216_0047
Revises: 20261216_0046
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261216_0047"
down_revision = "20261216_0046"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("reports", sa.Column("story_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("reports", sa.Column("target_kind", sa.String(32), server_default="legacy", nullable=False))
    # Old revisions can continue writing during a candidate-only rollout.
    # Historical rows can have lost a child comment or post through SET NULL.
    # Even a remaining post ID may originally have accompanied a comment.
    # Preserve that uncertainty; only the new API writes an explicit kind.
    op.create_foreign_key("fk_reports_story", "reports", "social_stories", ["story_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_reports_open_created", "reports", ["status", "created_at"])
    op.create_index("ix_reports_reporter_created", "reports", ["reporter_user_id", "created_at"])
    op.create_table("moderation_actions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("report_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("reports.id", ondelete="SET NULL"), nullable=True),
        sa.Column("operator", sa.String(255), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("target_type", sa.String(32), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rationale", sa.String(1000), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade():
    op.drop_table("moderation_actions")
    op.drop_index("ix_reports_reporter_created", table_name="reports")
    op.drop_index("ix_reports_open_created", table_name="reports")
    op.drop_constraint("fk_reports_story", "reports", type_="foreignkey")
    op.drop_column("reports", "story_id")
    op.drop_column("reports", "target_kind")
