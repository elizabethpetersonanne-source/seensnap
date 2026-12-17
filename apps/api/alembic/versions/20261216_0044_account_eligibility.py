"""Require adult eligibility confirmation, including for existing accounts.

Revision ID: 20261216_0044
Revises: 20261113_0043
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261216_0044"
down_revision = "20261113_0043"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "account_eligibility",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("over_18", sa.Boolean(), nullable=False),
        sa.Column("policy_version", sa.String(32), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
    )
    # Deliberately no backfill: historic use is not evidence of age eligibility.


def downgrade():
    op.drop_table("account_eligibility")
