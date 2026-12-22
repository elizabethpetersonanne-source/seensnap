from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from app.core.config import Settings, settings
from app.models.entitlements import BillingSyncState, EntitlementGrant
from app.models.user import User
from app.services import billing, entitlements
from app.services.premium_launch import temporary_beta_grants, beta_finalization_preview, end_temporary_beta

NOW = datetime(2026, 12, 16, 16, tzinfo=timezone.utc)
CUTOFF = datetime(2026, 11, 30, 5, tzinfo=timezone.utc)
PRODUCT = "com.seensnap.premium.monthly"


def member(db, *, created_at=CUTOFF-timedelta(days=1), **kwargs):
    user = User(id=uuid4(), email=f"{uuid4()}@example.invalid", auth_provider="apple", created_at=created_at, **kwargs)
    db.add(user); db.commit()
    return user


def grant(db, user, source="beta", **kwargs):
    row = EntitlementGrant(user_id=user.id, source=source, tier="premium", verified=True,
        starts_at=CUTOFF-timedelta(days=2), **kwargs)
    db.add(row); db.commit()
    return row


def migration():
    spec = importlib.util.spec_from_file_location("lifetime_migration", Path(__file__).parents[1] / "alembic/versions/20261216_0045_founder_lifetime_premium.py")
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def test_lifetime_cutoff_is_fixed_and_preserves_paid_access_and_revocation(db):
    existing = member(db)
    old_beta = grant(db, existing)
    without_beta = member(db)
    excluded = [member(db, created_at=CUTOFF), member(db, created_at=CUTOFF+timedelta(days=1)),
                member(db, status="deleted"), member(db, is_demo=True), member(db, status="suspended")]
    revoked = member(db); grant(db, revoked, revoked_at=NOW-timedelta(days=1)); excluded.append(revoked)
    expired = member(db); expired_beta = grant(db, expired, ends_at=NOW-timedelta(days=1))
    paid = grant(db, existing, "purchase", ends_at=NOW+timedelta(days=4), payload={"provider":"revenuecat", "environment":"PRODUCTION"})
    backfill = migration()
    assert backfill.COHORT_CUTOFF == CUTOFF
    assert backfill.grant_existing_member_lifetime(db.connection(), now=NOW) == 3
    db.commit(); db.expire_all()
    for person in [existing, without_beta, expired]:
        access = entitlements.resolve_entitlement(db, person.id, now=NOW)
        assert access.is_lifetime and not access.is_beta and access.expires_at is None
        assert access.concierge_monthly_cap is None
        lifetime = db.scalar(select(EntitlementGrant).where(EntitlementGrant.user_id==person.id, EntitlementGrant.source=="founder_lifetime"))
        assert lifetime.payload["eligibility_before"] == CUTOFF.isoformat()
        assert lifetime.payload["migration"] == "20261216_0045"
    for person in excluded:
        assert not entitlements.resolve_entitlement(db, person.id, now=NOW).is_lifetime
    assert old_beta.ends_at.replace(tzinfo=timezone.utc) == NOW
    assert expired_beta.ends_at.replace(tzinfo=timezone.utc) == NOW-timedelta(days=1)
    assert paid.revoked_at is None
    lifetime = db.scalar(select(EntitlementGrant).where(EntitlementGrant.user_id==without_beta.id, EntitlementGrant.source=="founder_lifetime"))
    lifetime.revoked_at = NOW; db.commit()
    assert backfill.grant_existing_member_lifetime(db.connection(), now=NOW+timedelta(days=100)) == 0
    assert entitlements.resolve_entitlement(db, without_beta.id, now=NOW).tier == "free"
    assert db.scalar(select(func.count()).select_from(EntitlementGrant).where(EntitlementGrant.source=="founder_lifetime")) == 3


def test_lifetime_test_override_is_reversible_and_refund_cannot_remove_cohort(db, monkeypatch):
    user = member(db)
    lifetime = grant(db, user, "founder_lifetime")
    purchase = grant(db, user, "purchase", ends_at=NOW+timedelta(days=5), payload={"provider":"revenuecat", "environment":"SANDBOX"})
    assert entitlements.resolve_entitlement(db, user.id, now=NOW).sources == ["founder_lifetime"]
    monkeypatch.setattr(settings, "billing_test_user_ids", str(user.id))
    assert entitlements.resolve_entitlement(db, user.id, now=NOW).sources == ["purchase"]
    billing._apply_subscriber(db,user.id,{"original_app_user_id":str(user.id),"subscriptions":{}},
                              snapshot_started_at=NOW,now=NOW)
    db.commit()
    assert entitlements.resolve_entitlement(db, user.id, now=NOW).tier == "free"
    monkeypatch.setattr(settings, "billing_test_user_ids", "")
    assert entitlements.resolve_entitlement(db, user.id, now=NOW).is_lifetime
    assert lifetime.revoked_at is None


def test_temporary_member_test_expires_on_reads_and_preserves_paid_access(db, monkeypatch):
    from app.api.routes.billing import configuration
    user, other = member(db), member(db)
    lifetime = grant(db, user, "founder_lifetime")
    second = grant(db, other, "founder_lifetime")
    start = datetime.now(timezone.utc) - timedelta(days=1)
    lifetime.starts_at = second.starts_at = start
    db.commit()
    monkeypatch.setenv("K_REVISION", "seensnap-api-staging-billing-sandbox-test")
    clock = int(NOW.timestamp())
    monkeypatch.setattr("app.core.config.time", lambda: clock)
    for key, value in dict(billing_sandbox_member_id=user.id, billing_sandbox_member_until=clock+86400,
                           billing_test_user_ids="", billing_sandbox_sales_enabled=True, billing_enabled=False,
                           premium_product_ids=PRODUCT, revenuecat_webhook_token="test", revenuecat_app_id="test",
                           revenuecat_secret_api_key="test", beta_premium_auto_grant=False).items():
        monkeypatch.setattr(settings, key, value)
    settings.validate_production_safety()
    assert configuration(user, db)["purchase_allowed"]
    assert not configuration(other, db)["purchases_enabled"]
    assert entitlements.resolve_entitlement(db, other.id).is_lifetime
    paid = grant(db, user, "purchase", payload={"provider":"revenuecat", "environment":"PRODUCTION"})
    paid.starts_at, paid.ends_at = start, start+timedelta(days=5)
    db.commit()
    billing._apply_subscriber(db, user.id, {"original_app_user_id":str(user.id), "subscriptions":{}},
                              snapshot_started_at=NOW, now=NOW)
    db.commit()
    assert paid.revoked_at is None and not configuration(user, db)["purchase_allowed"]
    sandbox = grant(db, user, "purchase", payload={"provider":"revenuecat", "environment":"SANDBOX"})
    sandbox.starts_at = start
    db.commit()
    clock += 86400
    assert not configuration(user, db)["purchases_enabled"]
    assert entitlements.resolve_entitlement(db, user.id).sources == ["founder_lifetime", "purchase"]
    assert lifetime.revoked_at is None and entitlements.resolve_entitlement(db, user.id).is_lifetime
    settings.validate_production_safety()  # A later cold start must also work.


def test_temporary_member_test_cannot_mix_with_stable_or_permanent_testers(monkeypatch):
    clock = int(NOW.timestamp())
    monkeypatch.setattr("app.core.config.time", lambda: clock)
    member_id = uuid4()
    config = Settings(_env_file=None, billing_sandbox_member_id=member_id, billing_sandbox_member_until=clock+300,
                      billing_sandbox_sales_enabled=True, revenuecat_secret_api_key="test", revenuecat_app_id="test",
                      revenuecat_webhook_token="test", premium_product_ids=PRODUCT)
    monkeypatch.setenv("K_REVISION", "seensnap-api-staging-stable")
    with pytest.raises(RuntimeError):
        config.validate_production_safety()
    monkeypatch.setenv("K_REVISION", "seensnap-api-staging-billing-sandbox-test")
    for key, value in (("billing_sandbox_member_until", 0), ("billing_sandbox_member_until", clock+86401),
                       ("billing_test_user_ids", str(uuid4())), ("billing_sandbox_member_id", None),
                       ("billing_enabled", True), ("billing_sandbox_sales_enabled", False)):
        with monkeypatch.context() as tmp, pytest.raises(RuntimeError):
            tmp.setattr(config, key, value)
            config.validate_production_safety()


def test_new_accounts_are_not_automatically_premium_and_public_billing_forbids_beta_grants(db):
    config = Settings(_env_file=None)
    assert config.beta_premium_auto_grant is False
    user = member(db, created_at=NOW)
    assert entitlements.grant_beta_premium(db, user.id) is None
    assert entitlements.resolve_entitlement(db, user.id, now=NOW).tier == "free"
    config.billing_enabled=True; config.beta_premium_auto_grant=True
    with pytest.raises(RuntimeError, match="BETA_PREMIUM_AUTO_GRANT"):
        config.validate_production_safety()


def test_beta_finalizer_is_explicit_idempotent_and_leaves_lifetime_and_paid_alone(db):
    user = member(db, created_at=CUTOFF+timedelta(days=1)); beta=grant(db, user)
    founder = member(db); founder_beta=grant(db, founder); lifetime=grant(db, founder, "founder_lifetime")
    paid=grant(db, user, "purchase", ends_at=NOW+timedelta(days=90))
    rows=temporary_beta_grants(db, NOW)
    preview=beta_finalization_preview(rows,NOW)
    assert preview["temporary_beta_grants_to_end"] == 1 and len(preview["fingerprint"])==64
    assert beta.ends_at is None  # preview does not mutate
    end_temporary_beta(rows,effective_at=NOW,now=NOW);db.commit()
    assert temporary_beta_grants(db,NOW)==[]
    assert founder_beta.ends_at is None and lifetime.ends_at is None and paid.revoked_at is None
    assert entitlements.resolve_entitlement(db,user.id,now=NOW).sources==["purchase"]


def configure_billing(monkeypatch):
    for name,value in {"revenuecat_secret_api_key":"test", "revenuecat_webhook_token":"test", "revenuecat_app_id":"test", "premium_product_ids":PRODUCT}.items():
        monkeypatch.setattr(settings,name,value)


def purchase_snapshot(user):
    return {"original_app_user_id":str(user.id),"subscriptions":{PRODUCT:{"store":"app_store","is_sandbox":False,
        "purchase_date":(NOW-timedelta(days=1)).isoformat(),"expires_date":(NOW+timedelta(days=29)).isoformat()}}}


def test_purchase_provider_network_releases_database_transaction(db,monkeypatch):
    configure_billing(monkeypatch)
    user=member(db); user_id=user.id
    value=purchase_snapshot(user)
    def fetch(_):
        assert not db.in_transaction()
        return value
    monkeypatch.setattr(billing,"fetch_subscriber",fetch)
    billing.sync_purchases(db,user_id,now=NOW)
    assert entitlements.resolve_entitlement(db,user_id,now=NOW).tier=="premium"


def test_deleted_account_webhook_does_not_fetch_missing_billing_profile(db,monkeypatch):
    configure_billing(monkeypatch)
    def forbidden(_):
        raise AssertionError("Deleted account must not call provider")
    monkeypatch.setattr(billing,"fetch_subscriber",forbidden)
    billing.sync_purchases(db,uuid4(),now=NOW)


def test_out_of_order_paid_snapshot_cannot_resurrect_newer_empty_snapshot(db):
    user=member(db)
    newer={"original_app_user_id":str(user.id),"subscriptions":{}}
    billing._apply_subscriber(db,user.id,newer,snapshot_started_at=NOW,now=NOW)
    billing._apply_subscriber(db,user.id,purchase_snapshot(user),snapshot_started_at=NOW-timedelta(seconds=1),now=NOW)
    assert entitlements.resolve_entitlement(db,user.id,now=NOW).tier=="free"
    assert db.get(BillingSyncState,user.id) is not None


def test_malformed_purchase_ownership_does_not_unlock_or_revoke(db):
    user=member(db)
    existing=grant(db,user,"purchase",ends_at=NOW+timedelta(days=2),payload={"provider":"revenuecat","environment":"PRODUCTION"})
    value=purchase_snapshot(user);value["original_app_user_id"]="$RCAnonymousID:unknown"
    with pytest.raises(HTTPException):
        billing._apply_subscriber(db,user.id,value,snapshot_started_at=NOW,now=NOW)
    assert existing.revoked_at is None and db.get(BillingSyncState,user.id) is None


def test_failed_and_empty_searches_do_not_consume_free_allowance(db):
    user=member(db,created_at=NOW)
    for i in range(6):
        decision=entitlements.reserve_concierge_decision(db,user.id,idempotency_key=f"failed-{i}",now=NOW)
        assert decision.allowed
        entitlements.finalize_concierge_decision(db,user.id,decision.decision_id,successful=False,now=NOW)
        db.commit()
    for i in range(3):
        decision=entitlements.reserve_concierge_decision(db,user.id,idempotency_key=f"good-{i}",now=NOW)
        assert decision.allowed
        entitlements.finalize_concierge_decision(db,user.id,decision.decision_id,successful=True,now=NOW);db.commit()
    assert not entitlements.reserve_concierge_decision(db,user.id,idempotency_key="fourth-good",now=NOW).allowed
