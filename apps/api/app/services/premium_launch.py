"""Explicit public-launch end of temporary beta access; never runs on signup."""
from datetime import datetime, timezone
import hashlib
import json

from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session, aliased

from app.models.entitlements import EntitlementGrant
from app.models.user import User


def temporary_beta_grants(db: Session, effective_at: datetime, *, lock: bool = False):
    lifetime = aliased(EntitlementGrant)
    lifetime_access = exists(select(lifetime.id).where(
        lifetime.user_id == EntitlementGrant.user_id, lifetime.source == "founder_lifetime",
        lifetime.tier == "premium", lifetime.verified.is_(True), lifetime.revoked_at.is_(None),
        lifetime.starts_at <= effective_at, lifetime.ends_at.is_(None),
    ))
    query = select(EntitlementGrant).join(User, User.id == EntitlementGrant.user_id).where(
        EntitlementGrant.source == "beta", EntitlementGrant.tier == "premium",
        EntitlementGrant.verified.is_(True), EntitlementGrant.revoked_at.is_(None),
        EntitlementGrant.starts_at <= effective_at,
        or_(EntitlementGrant.ends_at.is_(None), EntitlementGrant.ends_at > effective_at),
        User.status != "deleted", User.is_demo.is_(False), ~lifetime_access,
    ).order_by(EntitlementGrant.id)
    if lock:
        query = query.with_for_update(of=EntitlementGrant)
    return list(db.scalars(query))


def beta_finalization_preview(grants, effective_at: datetime) -> dict:
    # IDs never leave this process; the hash confirms the reviewed exact set.
    rows = [{"id": str(g.id), "ends_at": g.ends_at.isoformat() if g.ends_at else None} for g in grants]
    fingerprint = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    return {"temporary_beta_grants_to_end": len(grants), "effective_at": effective_at.isoformat(),
            "fingerprint": fingerprint, "lifetime_and_paid_grants": "unchanged"}


def end_temporary_beta(grants, *, effective_at: datetime, now: datetime | None = None):
    now = now or datetime.now(timezone.utc)
    for grant in grants:
        grant.ends_at = effective_at
        grant.updated_at = now
        grant.payload = {**(grant.payload or {}), "public_launch_finalization": {
            "effective_at": effective_at.isoformat(), "applied_at": now.isoformat(),
            "reason": "temporary_beta_access_ended_at_public_launch",
        }}
