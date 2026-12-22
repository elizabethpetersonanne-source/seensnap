from fastapi import APIRouter
from pydantic import BaseModel, Field, StrictBool
from app.api.dependencies import AuthenticatedUser, DbSession, require_active_user
from app.services.ai_consent import consent_status, set_concierge_consent

router = APIRouter()


class ConsentChoice(BaseModel):
    granted: StrictBool
    policy_version: str = Field(min_length=1, max_length=32)


@router.get("")
def get_consent(current_user: AuthenticatedUser, db: DbSession):
    return consent_status(db, current_user.id)


@router.put("")
def put_consent(payload: ConsentChoice, current_user: AuthenticatedUser, db: DbSession):
    # Withdrawal must remain possible even when the account is age-gated.
    if payload.granted:
        from app.services.eligibility import require_adult
        require_active_user(current_user)
        require_adult(db, current_user.id)
    return set_concierge_consent(db, current_user.id, granted=payload.granted, policy_version=payload.policy_version)
