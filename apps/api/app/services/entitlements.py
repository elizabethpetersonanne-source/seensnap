"""Oct-18 build brief §9 entitlement + Concierge allowance service.

Server-authoritative tier resolution. The `/me/entitlement` endpoint
is the only client-visible truth; a client-side `isPremium` boolean
is not accepted anywhere.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models.entitlements import ConciergeAllowanceEntry, EntitlementGrant
from app.core.config import settings


# Approved launch allowance: only a completed search with usable results counts.
CONCIERGE_FREE_MONTHLY_ALLOWANCE = 3
COMPLIMENTARY_SOURCES = frozenset({"beta", "founder_lifetime"})


Tier = Literal["premium", "free"]


@dataclass
class Entitlement:
    tier: Tier
    sources: list[str]
    expires_at: datetime | None  # last tier-ending moment across active grants, None = indefinite
    verified: bool
    concierge_monthly_cap: int | None  # None = effectively unlimited (fair-use ceiling set elsewhere)
    is_beta: bool
    is_lifetime: bool = False


def _first_of_month_utc(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _first_of_next_month_utc(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    year = now.year + (1 if now.month == 12 else 0)
    month = 1 if now.month == 12 else now.month + 1
    return now.replace(year=year, month=month, day=1, hour=0, minute=0, second=0, microsecond=0)


def _active_grants(db: Session, user_id: UUID, now: datetime | None = None) -> list[EntitlementGrant]:
    now = now or datetime.now(timezone.utc)
    rows = db.scalars(
        select(EntitlementGrant).where(
            EntitlementGrant.user_id == user_id,
            EntitlementGrant.revoked_at.is_(None),
            EntitlementGrant.verified.is_(True),
            EntitlementGrant.starts_at <= now,
            or_(EntitlementGrant.ends_at.is_(None), EntitlementGrant.ends_at > now),
        )
    ).all()
    billing_test = str(user_id) in settings.billing_test_users()
    return [g for g in rows
        if not (billing_test and g.source in COMPLIMENTARY_SOURCES)
        and not (g.source == "purchase" and g.payload.get("environment") == "SANDBOX" and not billing_test)]


def resolve_entitlement(db: Session, user_id: UUID, now: datetime | None = None) -> Entitlement:
    """Return the user's current entitlement. Beta/legacy source alone
    is enough to grant Premium; a cancelled-but-still-valid subscription
    remains active until its ends_at. Earned/promo + purchased grants
    coexist — the resolver takes the premium tier if ANY active grant
    is premium, and the last ends_at as the composite expiry."""
    grants = _active_grants(db, user_id, now=now)
    is_premium = any(g.tier == "premium" for g in grants)
    is_beta = any(g.source == "beta" and g.tier == "premium" for g in grants)
    is_lifetime = any(g.source == "founder_lifetime" and g.tier == "premium" and g.ends_at is None for g in grants)
    # Access ends only when ALL grants giving this tier have ended.
    tier_grants = [g for g in grants if g.tier == "premium"] if is_premium else grants
    expiries = [g.ends_at for g in tier_grants if g.ends_at is not None]
    expires_at = max(expiries) if expiries and len(expiries) == len(tier_grants) else None
    # Oct-18 §9: Premium is unlimited (configured fair-use elsewhere).
    monthly_cap = None if is_premium else CONCIERGE_FREE_MONTHLY_ALLOWANCE
    return Entitlement(
        tier="premium" if is_premium else "free",
        sources=sorted({g.source for g in grants}),
        expires_at=expires_at,
        verified=True,  # an authenticated server-confirmed Free plan is also known
        concierge_monthly_cap=monthly_cap,
        is_beta=is_beta,
        is_lifetime=is_lifetime,
    )


def grant_beta_premium(db: Session, user_id: UUID) -> EntitlementGrant | None:
    """Create once during beta. Expired/revoked grants must never resurrect."""
    if not settings.beta_premium_auto_grant or str(user_id) in settings.billing_test_users():
        return None
    from app.models.user import User
    db.scalar(select(User.id).where(User.id == user_id).with_for_update())
    existing = db.scalar(
        select(EntitlementGrant).where(
            EntitlementGrant.user_id == user_id,
            EntitlementGrant.source == "beta",
        )
    )
    if existing is not None:
        return existing
    grant = EntitlementGrant(
        id=uuid4(),
        user_id=user_id,
        source="beta",
        tier="premium",
        verified=True,
        payload={"reason": "beta_signup_grant"},
    )
    db.add(grant)
    db.flush()
    return grant


# ─── Concierge allowance ────────────────────────────────────────────


@dataclass
class AllowanceDecision:
    allowed: bool
    remaining: int | None  # None = premium / no cap
    reason: str
    decision_id: UUID | None  # set if reserved
    resets_at: datetime


def _active_period_entries(db: Session, user_id: UUID, now: datetime | None = None) -> list[ConciergeAllowanceEntry]:
    period_start = _first_of_month_utc(now)
    rows = db.scalars(
        select(ConciergeAllowanceEntry).where(
            ConciergeAllowanceEntry.user_id == user_id,
            ConciergeAllowanceEntry.period_start == period_start,
            ConciergeAllowanceEntry.state.in_(["reserved", "consumed"]),
        )
    ).all()
    return list(rows)


def reserve_concierge_decision(
    db: Session,
    user_id: UUID,
    *,
    idempotency_key: str,
    now: datetime | None = None,
) -> AllowanceDecision:
    """Atomically reserve a Concierge slot for the current month.
    Premium always allowed; Free gets up to CONCIERGE_FREE_MONTHLY_ALLOWANCE.

    Idempotent: the same idempotency_key always resolves to the same
    reservation outcome. Retries don't double-charge; a decision that
    later fails/returns-no-results can be `released` without consuming
    the slot."""
    from app.models.user import User
    db.scalar(select(User.id).where(User.id == user_id).with_for_update())
    now = now or datetime.now(timezone.utc)
    # Abandoned work cannot permanently consume a future free-plan slot.
    from sqlalchemy import update
    db.execute(update(ConciergeAllowanceEntry).where(
        ConciergeAllowanceEntry.user_id == user_id, ConciergeAllowanceEntry.state == "reserved",
        ConciergeAllowanceEntry.reserved_at < now - timedelta(seconds=150),
    ).values(state="released", finalized_at=now))
    period_start = _first_of_month_utc(now)
    period_end = _first_of_next_month_utc(now)
    ent = resolve_entitlement(db, user_id, now=now)

    # Premium is uncapped, with the same reserve/finalize lifecycle for recovery.
    if ent.tier == "premium":
        # Keep one reservation per request key, without cap enforcement.
        existing = db.scalar(
            select(ConciergeAllowanceEntry).where(
                ConciergeAllowanceEntry.user_id == user_id,
                ConciergeAllowanceEntry.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            if existing.state == "released":
                existing.state = "reserved"
                existing.reserved_at = now
                existing.period_start, existing.period_end = period_start, period_end
                existing.finalized_at = None
            return AllowanceDecision(
                allowed=True,
                remaining=None,
                reason="premium",
                decision_id=existing.decision_id,
                resets_at=period_end,
            )
        decision_id = uuid4()
        db.add(ConciergeAllowanceEntry(
            id=uuid4(),
            user_id=user_id,
            period_start=period_start,
            period_end=period_end,
            decision_id=decision_id,
            state="reserved",
            idempotency_key=idempotency_key,
        ))
        db.flush()
        return AllowanceDecision(
            allowed=True,
            remaining=None,
            reason="premium",
            decision_id=decision_id,
            resets_at=period_end,
        )

    # Free — check idempotency first.
    existing = db.scalar(
        select(ConciergeAllowanceEntry).where(
            ConciergeAllowanceEntry.user_id == user_id,
            ConciergeAllowanceEntry.idempotency_key == idempotency_key,
        )
    )
    if existing is not None and existing.state != "released":
        in_period = _active_period_entries(db, user_id, now=now)
        return AllowanceDecision(
            allowed=existing.state in ("reserved", "consumed"),
            remaining=max((CONCIERGE_FREE_MONTHLY_ALLOWANCE - len(in_period)), 0),
            reason="idempotent_replay",
            decision_id=existing.decision_id,
            resets_at=period_end,
        )

    in_period = _active_period_entries(db, user_id, now=now)
    used = len(in_period)
    if used >= CONCIERGE_FREE_MONTHLY_ALLOWANCE:
        return AllowanceDecision(
            allowed=False,
            remaining=0,
            reason="monthly_cap_reached",
            decision_id=None,
            resets_at=period_end,
        )
    if existing is not None:
        existing.state = "reserved"
        existing.reserved_at = now
        existing.finalized_at = None
        existing.period_start, existing.period_end = period_start, period_end
        db.flush()
        return AllowanceDecision(True, max(CONCIERGE_FREE_MONTHLY_ALLOWANCE - used - 1, 0),
                                 "retry_reserved", existing.decision_id, period_end)
    decision_id = uuid4()
    db.add(ConciergeAllowanceEntry(
        id=uuid4(),
        user_id=user_id,
        period_start=period_start,
        period_end=period_end,
        decision_id=decision_id,
        state="reserved",
        idempotency_key=idempotency_key,
    ))
    db.flush()
    return AllowanceDecision(
        allowed=True,
        remaining=max(CONCIERGE_FREE_MONTHLY_ALLOWANCE - used - 1, 0),
        reason="within_allowance",
        decision_id=decision_id,
        resets_at=period_end,
    )


def finalize_concierge_decision(
    db: Session,
    user_id: UUID,
    decision_id: UUID,
    *,
    successful: bool,
    now: datetime | None = None,
) -> None:
    """Mark a reserved decision consumed (if the Concierge returned
    usable results) or released (error / no results / user cancelled).
    Only consumed slots count toward the monthly cap."""
    now = now or datetime.now(timezone.utc)
    row = db.scalar(
        select(ConciergeAllowanceEntry).where(
            ConciergeAllowanceEntry.user_id == user_id,
            ConciergeAllowanceEntry.decision_id == decision_id,
        )
    )
    if row is None or row.state != "reserved":
        return
    row.state = "consumed" if successful else "released"
    row.finalized_at = now
