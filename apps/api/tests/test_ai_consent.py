"""No personal AI request or allowance reservation without a current explicit choice."""
from uuid import uuid4
import pytest
from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.user import User
from app.models.ai_consent import ConciergeConsent
from app.models.entitlements import ConciergeAllowanceEntry, ConciergeRequest
from app.services import ai_consent, concierge
from app.api.routes import ai_consent as consent_routes, concierge as routes


def grant_concierge(db, user_id):
    """Explicit permission for existing retrieval-domain fixtures (not a production default)."""
    return ai_consent.set_concierge_consent(db, user_id, granted=True, policy_version=ai_consent.POLICY_VERSION)


def consent_user(db):
    user = User(id=uuid4(), email=f"{uuid4()}@example.invalid", auth_provider="test")
    db.add(user); db.commit()
    return user


def test_choice_is_opt_in_versioned_and_reversible(db):
    user = consent_user(db)
    assert not consent_routes.get_consent(user, db)["granted"]
    with pytest.raises(HTTPException) as error:
        ai_consent.set_concierge_consent(db, user.id, granted=True, policy_version="old")
    assert error.value.status_code == 409
    assert db.get(ConciergeConsent, user.id) is None
    assert grant_concierge(db, user.id)["granted"]
    denied = consent_routes.put_consent(consent_routes.ConsentChoice(granted=False, policy_version=ai_consent.POLICY_VERSION), user, db)
    assert not denied["granted"]
    assert db.get(ConciergeConsent, user.id).updated_at is not None


def test_no_permission_means_no_provider_and_no_quota_or_receipt(db, monkeypatch):
    user = consent_user(db)
    monkeypatch.setattr(concierge, "_call_configured_model", lambda *a, **kw: pytest.fail("personal data sent without consent"))
    with pytest.raises(HTTPException) as error:
        routes.post_concierge_decision(routes.ConciergeDecisionRequest(intent="My favorite comedy", idempotency_key="no-consent-1"), user, db)
    assert error.value.status_code == 403 and error.value.detail["code"] == "ai_consent_required"
    for model in (ConciergeAllowanceEntry, ConciergeRequest):
        assert db.scalar(select(func.count()).select_from(model)) == 0
    with pytest.raises(HTTPException):
        concierge.resolve_concierge_decision(db, user.id, "My favorite comedy")
    assert db.scalar(select(func.count()).select_from(ConciergeAllowanceEntry)) == 0


def test_revocation_blocks_subsequent_calls_and_resume(db, monkeypatch):
    user = consent_user(db)
    grant_concierge(db, user.id)
    calls = []
    monkeypatch.setattr(concierge, "_call_configured_model", lambda *a, **kw: calls.append(kw) or {})
    concierge._call_personal_model(db, user.id, "comedy", context_summary="taste")
    # A second session revokes permission: identity-map state cannot override it.
    with Session(db.get_bind()) as other:
        ai_consent.set_concierge_consent(other, user.id, granted=False, policy_version=ai_consent.POLICY_VERSION)
    with pytest.raises(HTTPException):
        concierge._call_personal_model(db, user.id, "continue", context_summary="taste")
    with pytest.raises(HTTPException):
        routes.post_concierge_refinement(uuid4(), routes.ConciergeRefineRequest(kind="continue_search", idempotency_key="revoked-resume"), user, db)
    assert len(calls) == 1
    assert db.scalar(select(func.count()).select_from(ConciergeAllowanceEntry)) == 0


def test_provider_change_needs_new_disclosure(db, monkeypatch):
    user = consent_user(db); grant_concierge(db, user.id)
    monkeypatch.setattr(settings, "concierge_ai_provider", "anthropic")
    with pytest.raises(HTTPException) as error:
        concierge._call_personal_model(db, user.id, "my taste")
    assert error.value.status_code == 503
    # User can still revoke permission when provider configuration changes.
    assert not ai_consent.set_concierge_consent(db, user.id, granted=False, policy_version=ai_consent.POLICY_VERSION)["granted"]


def test_disclosure_matches_actual_bounded_payload():
    context = concierge.PersonalContext()
    import json
    payload = json.loads(concierge._context_summary_for_prompt(context))
    assert not {"email", "name", "messages", "posts", "user_id"} & set(payload)
    assert "Google Vertex AI" in ai_consent.DISCLOSURE


def test_http_consent_account_isolation_and_reservation_boundary(db, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.dependencies import get_db
    from app.core.security import create_access_token
    from app.services.eligibility import attest_age, AGE_POLICY_VERSION
    first, second = consent_user(db), consent_user(db)
    attest_age(db, first.id, over_18=True, policy_version=AGE_POLICY_VERSION)
    attest_age(db, second.id, over_18=True, policy_version=AGE_POLICY_VERSION)
    app = FastAPI()
    app.include_router(routes.router, prefix="/me/concierge")
    app.include_router(consent_routes.router, prefix="/me/concierge/consent")
    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app, headers={"Authorization": f"Bearer {create_access_token(first.id, first.email, first.auth_provider)}"})
    payload = {"intent": "A fun movie", "idempotency_key": "http-consent-test"}
    response = client.post("/me/concierge/decision", json=payload)
    assert response.status_code == 403 and response.json()["detail"]["code"] == "ai_consent_required"
    assert db.scalar(select(func.count()).select_from(ConciergeAllowanceEntry)) == 0
    assert client.put("/me/concierge/consent", json={"granted": "true", "policy_version": ai_consent.POLICY_VERSION}).status_code == 422
    assert client.put("/me/concierge/consent", json={"granted": True, "policy_version": ai_consent.POLICY_VERSION, "user_id": str(second.id)}).status_code == 200
    assert db.get(ConciergeConsent, second.id) is None
    assert client.get("/me/concierge/consent").json()["granted"]
    # Successful consent is not a purchase or an allowance reservation.
    assert db.scalar(select(func.count()).select_from(ConciergeAllowanceEntry)) == 0
    assert client.put("/me/concierge/consent", json={"granted": False, "policy_version": ai_consent.POLICY_VERSION}).status_code == 200
    assert client.post("/me/concierge/decision", json=payload).status_code == 403
    assert client.put("/me/concierge/consent", headers={"Authorization": ""}, json={"granted": True, "policy_version": ai_consent.POLICY_VERSION}).status_code == 401
