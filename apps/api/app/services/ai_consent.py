"""A current, explicit choice is required before personal prompts leave SeenSnap.

Recheck on each external model call so a revoked choice stops subsequent calls
within an in-flight search. Requests already sent cannot be recalled.
"""
from datetime import datetime, timezone
import os
from fastapi import HTTPException
from sqlalchemy import select
from app.core.config import settings
from app.models.ai_consent import ConciergeConsent

POLICY_VERSION = "2026-12-16"
PROVIDER = "vertex"
PROVIDER_NAME = "Google Vertex AI (Gemini)"
DISCLOSURE = (
    "To answer your request, SeenSnap sends your search and follow-up messages, "
    "a limited summary of your rated, ranked, saved, liked and disliked titles, "
    "SceneDNA taste signals, region and selected streaming services to Google Vertex AI (Gemini). "
    "We do not include your name, email, private messages or social posts in this AI request. "
    "Do not enter sensitive personal information in your search. "
    "This is optional: you can still use Swipe, For You, lists and Social without Concierge. "
    "You can withdraw permission in Privacy & Visibility. Withdrawal stops future AI requests; "
    "it does not recall information already sent."
)


def consent_status(db, user_id):
    # Select columns, not ORM identity-cache state, to observe other-session revocation.
    row = db.execute(select(ConciergeConsent.granted, ConciergeConsent.policy_version,
        ConciergeConsent.provider, ConciergeConsent.updated_at).where(ConciergeConsent.user_id == user_id)).first()
    configured = (settings.concierge_ai_provider or os.environ.get("CONCIERGE_AI_PROVIDER", "")).strip().lower()
    return {"granted": bool(row and row.granted and row.policy_version == POLICY_VERSION and row.provider == PROVIDER),
        "policy_version": POLICY_VERSION, "provider": PROVIDER, "provider_name": PROVIDER_NAME,
        "disclosure": DISCLOSURE, "available": configured in ("", PROVIDER),
        "updated_at": row.updated_at.isoformat() if row else None}


def require_concierge_consent(db, user_id):
    state = consent_status(db, user_id)
    if not state["available"]:
        raise HTTPException(503, detail={"code": "ai_provider_disclosure_required", "message": "Concierge is temporarily unavailable while its privacy information is updated."})
    if not state["granted"]:
        raise HTTPException(403, detail={"code": "ai_consent_required", "message": "Please review and allow Concierge's use of Google Vertex AI before searching.", "policy_version": POLICY_VERSION})


def set_concierge_consent(db, user_id, *, granted, policy_version):
    if policy_version != POLICY_VERSION:
        raise HTTPException(409, detail={"code": "ai_consent_version_changed", "message": "Review the latest Concierge privacy information."})
    if granted and not consent_status(db, user_id)["available"]:
        raise HTTPException(503, detail={"code": "ai_provider_disclosure_required"})
    # Serialize concurrent allow/revoke choices for an account. No network call inside lock.
    from app.models.user import User
    db.scalar(select(User).where(User.id == user_id).with_for_update())
    row = db.get(ConciergeConsent, user_id, populate_existing=True)
    if row is None:
        row = ConciergeConsent(user_id=user_id)
        db.add(row)
    row.granted, row.policy_version, row.provider = granted, POLICY_VERSION, PROVIDER
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return consent_status(db, user_id)
