from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import CurrentUser, OptionalCurrentUser, get_db
from app.api.routes.auth import router
from app.core.limiter import limiter
from app.core.security import create_access_token
from app.models.eligibility import AccountEligibility
from app.models.user import User
from app.services.eligibility import AGE_POLICY_VERSION, age_eligibility, attest_age


@pytest.fixture
def age_client(db, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "age_eligibility_enforced", True)
    # Also allows this focused suite to run before the full fixture table list.
    AccountEligibility.__table__.create(db.bind, checkfirst=True)
    user = User(id=uuid4(), email=f"{uuid4()}@example.invalid", auth_provider="google")
    other = User(id=uuid4(), email=f"{uuid4()}@example.invalid", auth_provider="google")
    db.add_all([user, other]); db.commit()
    app = FastAPI(); app.state.limiter = limiter
    app.include_router(router, prefix="/auth")
    app.dependency_overrides[get_db] = lambda: db

    @app.get("/private")
    def private(current_user: CurrentUser):
        return {"owner": str(current_user.id)}

    @app.get("/public")
    def public(current_user: OptionalCurrentUser):
        return {"owner": str(current_user.id) if current_user else None}

    with TestClient(app) as client:
        client.headers["Authorization"] = f"Bearer {create_access_token(user.id, user.email, 'google')}"
        yield client, user, other


def test_existing_account_and_public_authenticated_access_require_confirmation(db, age_client):
    client, user, other = age_client
    response = client.get("/auth/me")
    assert response.status_code == 200
    assert response.json()["age_eligibility"] == "required"
    assert response.json()["age_policy_version"] == AGE_POLICY_VERSION
    for path in ["/private", "/public"]:
        response = client.get(path)
        assert response.status_code == 403
        assert response.json()["detail"]["error"] == "age_confirmation_required"
    assert client.get("/auth/deletion-requirements").status_code == 200
    assert client.get("/public", headers={"Authorization": ""}).status_code == 200


def test_adult_attestation_unlocks_only_own_account_and_persists_minimum_record(db, age_client):
    client, user, other = age_client
    response = client.post("/auth/eligibility", json={"over_18": True, "policy_version": AGE_POLICY_VERSION, "user_id": str(other.id)})
    assert response.status_code == 200
    assert response.json()["age_eligibility"] == "eligible"
    assert client.get("/private").json()["owner"] == str(user.id)
    assert client.get("/public").json()["owner"] == str(user.id)
    assert client.get("/auth/me").json()["age_eligibility"] == "eligible"
    record = db.get(AccountEligibility, user.id)
    assert record.over_18 and record.confirmed_at is not None and record.policy_version == AGE_POLICY_VERSION
    assert db.get(AccountEligibility, other.id) is None
    assert set(AccountEligibility.__table__.columns.keys()) == {"user_id", "over_18", "policy_version", "confirmed_at"}


def test_underage_is_persisted_blocked_and_cannot_self_override(db, age_client):
    client, user, _ = age_client
    response = client.post("/auth/eligibility", json={"over_18": False, "policy_version": AGE_POLICY_VERSION})
    assert response.status_code == 200 and response.json()["age_eligibility"] == "restricted"
    for path in ["/private", "/public"]:
        assert client.get(path).json()["detail"]["error"] == "age_restricted"
    assert client.get("/auth/me").json()["age_eligibility"] == "restricted"
    assert client.get("/auth/deletion-requirements").status_code == 200
    assert client.post("/auth/eligibility", json={"over_18": True, "policy_version": AGE_POLICY_VERSION}).status_code == 403
    assert not db.get(AccountEligibility, user.id).over_18


@pytest.mark.parametrize("value", ["true", "false", 1, 0, None])
def test_age_is_explicit_boolean_not_coerced(db, age_client, value):
    client, user, _ = age_client
    assert client.post("/auth/eligibility", json={"over_18": value, "policy_version": AGE_POLICY_VERSION}).status_code == 422
    assert db.get(AccountEligibility, user.id) is None


def test_missing_and_outdated_policy_dont_unlock_account(db, age_client):
    client, user, _ = age_client
    assert client.post("/auth/eligibility", json={"over_18": True}).status_code == 422
    assert client.post("/auth/eligibility", json={"over_18": True, "policy_version": "older"}).status_code == 409
    db.add(AccountEligibility(user_id=user.id, over_18=True, policy_version="older", confirmed_at=datetime.now(timezone.utc))); db.commit()
    assert age_eligibility(db, user.id) == "required"
    assert client.get("/private").status_code == 403


def test_apple_and_google_sessions_retain_age_status(db, monkeypatch):
    from app.services import auth
    AccountEligibility.__table__.create(db.bind, checkfirst=True)
    monkeypatch.setattr(auth, "verify_google_identity_token", lambda _: auth.GoogleIdentity("google-age", "google-age@example.invalid", "Adult", None))
    monkeypatch.setattr(auth, "verify_apple_identity_token", lambda _: auth.AppleIdentity("apple-age", "apple-age@example.invalid", None))
    for authenticate in (auth.authenticate_with_google, auth.authenticate_with_apple):
        response = authenticate(db, "signed-test-token")
        assert response.user.age_eligibility == "required"
        attest_age(db, response.user.user_id, over_18=True, policy_version=AGE_POLICY_VERSION)
        assert authenticate(db, "signed-test-token").user.age_eligibility == "eligible"


def test_suspended_account_cannot_use_features_or_change_attestation(db, age_client):
    client, user, _ = age_client
    attest_age(db, user.id, over_18=True, policy_version=AGE_POLICY_VERSION)
    user.status = "suspended"; db.commit()
    for path in ["/private", "/public"]:
        response = client.get(path)
        assert response.status_code == 403
        assert response.json()["detail"]["error"] == "account_restricted"
    assert client.get("/auth/me").json()["account_status"] == "suspended"
    assert client.get("/auth/deletion-requirements").status_code == 200
    assert client.post("/auth/eligibility", json={"over_18": True, "policy_version": AGE_POLICY_VERSION}).status_code == 403


def test_oauth_does_not_reactivate_suspended_account(db, monkeypatch):
    from app.services import auth
    AccountEligibility.__table__.create(db.bind, checkfirst=True)
    monkeypatch.setattr(auth, "verify_google_identity_token", lambda _: auth.GoogleIdentity("suspended", "suspended@example.invalid", "Account", None))
    response = auth.authenticate_with_google(db, "signed")
    user = db.get(User, response.user.user_id)
    user.status = "suspended"; db.commit()
    assert auth.authenticate_with_google(db, "signed").user.account_status == "suspended"
    assert db.get(User, user.id).status == "suspended"


def test_restricted_account_can_delete_itself_and_attestation(db, age_client, monkeypatch):
    from app.db.base import Base
    from app.services import billing
    from sqlalchemy.dialects.postgresql import ARRAY
    tables = [t for t in Base.metadata.tables.values() if not any(isinstance(c.type, ARRAY) for c in t.columns)]
    Base.metadata.create_all(db.bind, tables=tables if db.bind.dialect.name == "sqlite" else None)
    client, user, other = age_client
    owner_id = user.id
    attest_age(db, owner_id, over_18=False, policy_version=AGE_POLICY_VERSION)
    monkeypatch.setattr(billing, "delete_billing_customer", lambda uid: None)
    assert client.delete("/auth/me").status_code == 204
    assert db.get(AccountEligibility, owner_id) is None
    assert db.get(User, owner_id) is None
    assert db.get(User, other.id) is not None
    assert client.get("/auth/me").status_code == 401


def test_rollout_switch_only_exempts_unconfirmed_legacy_accounts(db, age_client, monkeypatch):
    from app.core.config import settings
    client, user, _ = age_client
    monkeypatch.setattr(settings, "age_eligibility_enforced", False)
    assert client.get("/private").status_code == 200
    assert client.get("/auth/me").json()["age_eligibility"] == "required"
    assert db.get(AccountEligibility, user.id) is None
    attest_age(db, user.id, over_18=False, policy_version=AGE_POLICY_VERSION)
    assert client.get("/private").json()["detail"]["error"] == "age_restricted"
