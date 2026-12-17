"""Honor the approved existing-member lifetime Premium cohort once.

Revision ID: 20261216_0045
Revises: 20261216_0044

The eligibility boundary is the end of Nov 29, 2026 in America/New_York,
when the owner approved lifetime Premium for everyone then on the platform.
It never follows deployment time. No signup/login hook calls this backfill.
"""
from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid5

from alembic import op
import sqlalchemy as sa

revision = "20261216_0045"
down_revision = "20261216_0044"
branch_labels = None
depends_on = None

COHORT_CUTOFF = datetime(2026, 11, 30, 5, tzinfo=timezone.utc)
COHORT_NAME = "existing_members_2026_11_29"


def _utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def grant_existing_member_lifetime(connection, *, now=None):
    """Auditable/idempotent grant; never revive deleted or withdrawn access.

    Existing beta records are retained and end when lifetime access starts.
    This avoids an old beta grant bypassing a later lifetime revocation.
    Revoked or explicitly withdrawn complimentary access is skipped. A naturally
    expired beta grant does not disqualify an otherwise eligible existing member.
    Paid refunds do not withdraw the separately promised complimentary access.
    """
    now = now or datetime.now(timezone.utc)
    metadata = sa.MetaData()
    users = sa.Table("users", metadata, sa.Column("id", sa.Uuid(), primary_key=True), autoload_with=connection)
    grants = sa.Table("entitlement_grants", metadata,
        sa.Column("id", sa.Uuid(), primary_key=True), sa.Column("user_id", sa.Uuid()), autoload_with=connection)
    candidates = connection.execute(sa.select(users.c.id, users.c.created_at).where(
        users.c.created_at < COHORT_CUTOFF, users.c.status == "active", users.c.is_demo.is_(False),
    )).mappings().all()
    by_user = {}
    if candidates:
        for row in connection.execute(sa.select(grants).where(
            grants.c.user_id.in_([u["id"] for u in candidates]),
            grants.c.source.in_(["beta", "founder_lifetime"]),
        )).mappings():
            by_user.setdefault(row["user_id"], []).append(row)
    created = 0
    for user in candidates:
        existing = by_user.get(user["id"], [])
        if any(g["source"] == "founder_lifetime" or g["revoked_at"] is not None
               or not g["verified"] or g["tier"] != "premium" for g in existing):
            continue
        grant_id = uuid5(NAMESPACE_URL, f"seensnap:{COHORT_NAME}:{user['id']}")
        connection.execute(grants.insert().values(
            id=grant_id, user_id=user["id"], source="founder_lifetime", tier="premium",
            starts_at=now, ends_at=None, verified=True, revoked_at=None,
            payload={"reason": "owner_approved_existing_member_lifetime_premium",
                     "cohort": COHORT_NAME, "eligibility_before": COHORT_CUTOFF.isoformat(),
                     "account_created_at": _utc(user["created_at"]).isoformat(),
                     "migration": revision, "granted_at": now.isoformat(),
                     "prior_beta_grant_ids": [str(g["id"]) for g in existing if g["source"] == "beta"]},
            created_at=now, updated_at=now,
        ))
        for previous in existing:
            if previous["source"] == "beta":
                # Preserve an already-ended beta period exactly; do not rewrite
                # history as though that old grant remained active until today.
                ended_at = previous["ends_at"]
                if ended_at is None or _utc(ended_at) > now:
                    ended_at = now
                connection.execute(grants.update().where(grants.c.id == previous["id"]).values(
                    ends_at=ended_at, updated_at=now,
                    payload={**(previous["payload"] or {}), "superseded_by_lifetime_grant": str(grant_id)},
                ))
        created += 1
    return created


def upgrade():
    op.create_table("billing_sync_states",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("snapshot_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False))
    grant_existing_member_lifetime(op.get_bind())


def downgrade():
    # Rolling back application code must not retract promised member benefits.
    # An intentional administrative revocation remains effective on re-upgrade.
    op.drop_table("billing_sync_states")
