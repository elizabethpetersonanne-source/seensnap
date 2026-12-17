"""Server-authoritative adult eligibility for every authenticated app surface."""
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.eligibility import AccountEligibility
from app.models.user import User

AGE_POLICY_VERSION = "2026-12-16"
AgeEligibility = Literal["required", "eligible", "restricted"]


def age_eligibility(db: Session, user_id: UUID) -> AgeEligibility:
    record = db.get(AccountEligibility, user_id)
    if record is not None and not record.over_18:
        return "restricted"
    if record is None or record.policy_version != AGE_POLICY_VERSION:
        return "required"
    return "eligible"


def require_adult(db: Session, user_id: UUID) -> None:
    state = age_eligibility(db, user_id)
    # Deploy the compatible clients before switching this on. Never exempt a
    # known under-age account, even during the temporary beta rollout window.
    if state == "required" and not settings.age_eligibility_enforced:
        return
    if state != "eligible":
        raise HTTPException(status_code=403, detail={
            "error": "age_restricted" if state == "restricted" else "age_confirmation_required",
            "message": "SeenSnap is available to adults aged 18 and over.",
            "policy_version": AGE_POLICY_VERSION,
        })


def attest_age(db: Session, user_id: UUID, *, over_18: bool, policy_version: str) -> None:
    if policy_version != AGE_POLICY_VERSION:
        raise HTTPException(status_code=409, detail={
            "error": "age_policy_changed", "policy_version": AGE_POLICY_VERSION,
            "message": "Please update SeenSnap before confirming your age.",
        })
    # Serialize attestations per account. A concurrent positive response must
    # never erase an under-age declaration. Existing users are NOT grandfathered.
    db.scalar(select(User).where(User.id == user_id).with_for_update())
    record = db.scalar(select(AccountEligibility).where(AccountEligibility.user_id == user_id).execution_options(populate_existing=True))
    if record is not None and not record.over_18:
        require_adult(db, user_id)
    if record is None:
        record = AccountEligibility(user_id=user_id)
        db.add(record)
    record.over_18 = over_18
    record.policy_version = AGE_POLICY_VERSION
    record.confirmed_at = datetime.now(timezone.utc)
    db.commit()
