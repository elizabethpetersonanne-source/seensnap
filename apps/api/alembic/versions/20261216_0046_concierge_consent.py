"""Explicit personal-data permission for Concierge; no inferred or backfilled consent."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
revision = "20261216_0046"
down_revision = "20261216_0045"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("concierge_consents",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("granted", sa.Boolean(), nullable=False),
        sa.Column("policy_version", sa.String(32), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))


def downgrade():
    op.drop_table("concierge_consents")
