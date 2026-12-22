import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).parents[1]))
from public_launch_check import assess


def service(values):
    return {"spec": {"template": {"spec": {"containers": [{"env": [
        {"name": key, **(value if isinstance(value, dict) else {"value": value})}
        for key, value in values.items()
    ]}]}}}}


class PublicLaunchCheckTests(unittest.TestCase):
    def configured(self):
        return {
            "SEENSNAP_RELEASE_COMMIT": "a" * 40,
            "BILLING_ENABLED": "true", "BETA_PREMIUM_AUTO_GRANT": "false",
            "AGE_ELIGIBILITY_ENFORCED": "true",
            "APPLE_BUNDLE_ID": "com.seensnap.app", "IOS_TEAM_ID": "7Z8CYNB749",
            "APPLE_SIGNIN_PRIVATE_KEY": {"valueFrom": {"secretKeyRef": {"name": "private-apple-key-secret", "key": "latest"}}},
            "APPLE_SIGNIN_KEY_ID": "private-apple-key-id",
            "REVENUECAT_SECRET_API_KEY": "secret-never-print",
            "REVENUECAT_WEBHOOK_TOKEN": {"valueFrom": {"secretKeyRef": {"name": "private-secret-name", "key": "1"}}},
            "REVENUECAT_APP_ID": "private-app-value",
            "PREMIUM_PRODUCT_IDS": "com.seensnap.premium.monthly,com.seensnap.premium.annual",
            "CONCIERGE_AI_PROVIDER": "vertex", "CONCIERGE_AI_MODEL": "configured-model",
            "CONCIERGE_AI_LOCATION": "us", "MODERATION_IMAGE_PROVIDER": "vision",
            "MODERATION_IMAGE_PROJECT": "seensnap-staging",
            "BILLING_TEST_USER_IDS": "00000000-0000-4000-8000-000000000001",
        }

    def test_configuration_cannot_claim_live_acceptance_and_never_leaks_secrets(self):
        result = assess(service(self.configured()), "a" * 40)
        self.assertTrue(result["configuration_passed"])
        self.assertFalse(result["ready_for_public_release"])
        self.assertEqual(result["sandbox_tester_count"], 1)
        for value in ("secret-never-print", "private-secret-name", "private-app-value", "private-apple-key-secret", "private-apple-key-id", "00000000-0000-4000-8000-000000000001"):
            self.assertNotIn(value, json.dumps(result))

    def test_tester_only_sales_are_not_a_public_release(self):
        for flag in ("true", {"valueFrom": {"secretKeyRef": {}}}):
            with self.subTest(flag=flag):
                result = assess(service(dict(self.configured(), BILLING_SANDBOX_SALES_ENABLED=flag)))
                self.assertFalse(result["configuration_passed"])
                self.assertIn("BILLING_SANDBOX_SALES_ENABLED", result["configuration_blockers"][0])

    def test_member_override_must_be_absent_even_after_expiry(self):
        for key in ("BILLING_SANDBOX_MEMBER_ID", "BILLING_SANDBOX_MEMBER_UNTIL"):
            values = self.configured()
            values[key] = "1"
            self.assertFalse(assess(service(values))["configuration_passed"])

    def test_apple_deletion_requires_both_credentials_and_registered_identity(self):
        for field in ("APPLE_SIGNIN_PRIVATE_KEY", "APPLE_SIGNIN_KEY_ID", "APPLE_BUNDLE_ID", "IOS_TEAM_ID"):
            with self.subTest(field=field):
                config = self.configured()
                del config[field]
                result = assess(service(config))
                self.assertFalse(result["configuration_passed"])
                self.assertEqual(len(result["configuration_blockers"]), 1)
                self.assertIn(field, result["configuration_blockers"][0])
        config = self.configured()
        config.update(APPLE_SIGNIN_PRIVATE_KEY="private-apple-key-bytes", APPLE_BUNDLE_ID="other.bundle", IOS_TEAM_ID="OTHERTEAM")
        result = assess(service(config))
        self.assertFalse(result["configuration_passed"])
        self.assertEqual(result["apple_identity_matches"], {"APPLE_BUNDLE_ID": False, "IOS_TEAM_ID": False})
        self.assertNotIn("private-apple-key-bytes", json.dumps(result))

    def test_current_unconfigured_release_and_wrong_commit_fail_closed(self):
        result = assess(service({"SEENSNAP_RELEASE_COMMIT": "b" * 40}), "a" * 40)
        self.assertFalse(result["configuration_passed"])
        self.assertTrue(any("expected-commit" in item for item in result["configuration_blockers"]))
        self.assertTrue(any("AGE_ELIGIBILITY_ENFORCED" in item for item in result["configuration_blockers"]))
        self.assertTrue(any("BETA_PREMIUM_AUTO_GRANT" in item for item in result["configuration_blockers"]))

    def test_secret_flags_unapproved_products_and_invalid_testers_are_not_assumed_valid(self):
        config = self.configured()
        config.update(AGE_ELIGIBILITY_ENFORCED={"valueFrom": {"secretKeyRef": {}}},
                      PREMIUM_PRODUCT_IDS="com.seensnap.premium.monthly,other",
                      BILLING_TEST_USER_IDS="not-a-uuid")
        result = assess(service(config))
        self.assertFalse(result["configuration_passed"])
        self.assertEqual(len(result["configuration_blockers"]), 3)
