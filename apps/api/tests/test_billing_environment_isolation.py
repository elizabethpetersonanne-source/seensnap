from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.core.config import settings
from app.models.user import User
from app.services import billing, entitlements


def test_tester_sandbox_activity_cannot_revoke_or_extend_paid_access(db, monkeypatch):
    now = datetime.now(timezone.utc)
    product = "com.seensnap.premium.monthly"
    uid = uuid4()
    db.add(User(id=uid, email=f"{uid}@example.invalid", auth_provider="apple"))
    db.commit()
    monkeypatch.setattr(settings, "premium_product_ids", product)
    monkeypatch.setattr(settings, "revenuecat_secret_api_key", "test-key")
    monkeypatch.setattr(settings, "revenuecat_webhook_token", "test-token")
    monkeypatch.setattr(settings, "revenuecat_app_id", "test-app")
    monkeypatch.setattr(settings, "billing_test_user_ids", str(uid))

    def sync(*, sandbox, refunded=False):
        receipt = {
            "store": "app_store",
            "is_sandbox": sandbox,
            "purchase_date": (now - timedelta(days=1)).isoformat(),
            "expires_date": (now + timedelta(days=60 if sandbox else 10)).isoformat(),
            "refunded_at": now.isoformat() if refunded else None,
        }
        monkeypatch.setattr(billing, "fetch_subscriber", lambda _: {
            "original_app_user_id": str(uid), "subscriptions": {product: receipt},
        })
        billing.sync_purchases(db, uid, now=now)
        db.commit()

    def access(days=0):
        return entitlements.resolve_entitlement(db, uid, now=now + timedelta(days=days)).tier

    sync(sandbox=False)
    sync(sandbox=True)
    assert access(11) == "premium"  # Tester can use the sandbox grant.
    monkeypatch.setattr(settings, "billing_test_user_ids", "")
    assert access() == "premium"  # Real payment survives removal from testing.
    assert access(11) == "free"  # Sandbox did not extend the real payment.

    monkeypatch.setattr(settings, "billing_test_user_ids", str(uid))
    sync(sandbox=True, refunded=True)
    assert access() == "premium"
    assert access(11) == "free"
    sync(sandbox=False, refunded=True)
    assert access() == "free"
