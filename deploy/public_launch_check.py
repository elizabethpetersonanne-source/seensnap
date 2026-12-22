#!/usr/bin/env python3
"""Read-only launch configuration checks. Never reads secret values or changes resources.

A passing configuration is NOT purchase/device/legal acceptance. Run against the
serving revision after deploying the reviewed release and wiring billing.
"""
import argparse
import json
import re
from uuid import UUID

import launch_status

EXPECTED_PRODUCTS = {"com.seensnap.premium.monthly", "com.seensnap.premium.annual"}
EXPECTED_APPLE_IDENTITY = {"APPLE_BUNDLE_ID": "com.seensnap.app", "IOS_TEAM_ID": "7Z8CYNB749"}
LIVE_GATES = [
    "Apple products, prices, US availability and RevenueCat offering verified",
    "Apple review OAuth account works and its UUID is a configured sandbox tester",
    "Monthly/annual sandbox lifecycle and immediate server entitlement verified",
    "Founder lifetime cohort audited; temporary beta expiry preview reviewed",
    "Adult gate, AI consent/revocation and account deletion verified on release devices",
    "Google Cloud Vision upload checks and human report/removal workflow verified",
    "Discover/Swipe/My Picks speed and startup verified on iPhone and iPad",
    "Final privacy declarations, policies, screenshots and content rights reviewed",
    "Compatible native/web clients available before strict age gate activation",
]


def assess(service, expected_commit=None):
    container = service["spec"]["template"]["spec"]["containers"][0]
    env = {item["name"]: item for item in container.get("env", [])}

    def value(name):
        # Public flags and identifiers must be inspectable; secret references are
        # sufficient only for the dedicated presence checks below.
        return str(env.get(name, {}).get("value", "")).strip()

    def present(name):
        item = env.get(name, {})
        return bool(item.get("value") or item.get("valueFrom"))

    blockers = []
    commit = value("SEENSNAP_RELEASE_COMMIT")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        blockers.append("Serving revision must identify its full release commit.")
    if expected_commit and commit != expected_commit:
        blockers.append("Serving release does not match --expected-commit.")
    if "BILLING_SANDBOX_SALES_ENABLED" in env and value("BILLING_SANDBOX_SALES_ENABLED").lower() != "false":
        blockers.append("Disable BILLING_SANDBOX_SALES_ENABLED before public launch.")
    if {"BILLING_SANDBOX_MEMBER_ID", "BILLING_SANDBOX_MEMBER_UNTIL"} & env.keys():
        blockers.append("Remove temporary sandbox member settings before public launch.")
    for name, expected in (("BILLING_ENABLED", "true"), ("BETA_PREMIUM_AUTO_GRANT", "false"),
                           ("AGE_ELIGIBILITY_ENFORCED", "true")):
        if value(name).lower() != expected:
            blockers.append(f"Set and verify {name}={expected} for public launch.")
    required = ("REVENUECAT_SECRET_API_KEY", "REVENUECAT_WEBHOOK_TOKEN", "REVENUECAT_APP_ID")
    billing_presence = {name: present(name) for name in required}
    for name, exists in billing_presence.items():
        if not exists:
            blockers.append(f"Missing {name} configuration.")
    # services/apple_revocation.py requires these credentials for Apple-linked
    # account deletion. Presence cannot prove that the key can revoke access.
    apple_presence = {name: present(name) for name in ("APPLE_SIGNIN_PRIVATE_KEY", "APPLE_SIGNIN_KEY_ID")}
    for name, exists in apple_presence.items():
        if not exists:
            blockers.append(f"Missing {name}; Apple-linked account deletion must be configured.")
    apple_identity = {name: value(name) == expected for name, expected in EXPECTED_APPLE_IDENTITY.items()}
    for name, matches in apple_identity.items():
        if not matches:
            blockers.append(f"{name} must match the registered SeenSnap Apple identity.")
    products = {part.strip() for part in value("PREMIUM_PRODUCT_IDS").split(",") if part.strip()}
    if products != EXPECTED_PRODUCTS:
        blockers.append("PREMIUM_PRODUCT_IDS must contain exactly the approved monthly and annual IDs.")
    if value("CONCIERGE_AI_PROVIDER").lower() != "vertex":
        blockers.append("Concierge provider must match the Google Vertex AI consent disclosure.")
    for name in ("CONCIERGE_AI_MODEL", "CONCIERGE_AI_LOCATION"):
        if not value(name):
            blockers.append(f"Verify an explicit {name}; a model default does not establish live access.")
    if value("MODERATION_IMAGE_PROVIDER") != "vision":
        blockers.append("Set MODERATION_IMAGE_PROVIDER=vision and verify live photo checks.")
    if value("MODERATION_IMAGE_PROJECT") != launch_status.PROJECT:
        blockers.append("Set MODERATION_IMAGE_PROJECT to the reviewed SeenSnap Google Cloud project.")
    tester_count = 0
    try:
        testers = {str(UUID(part.strip())) for part in value("BILLING_TEST_USER_IDS").split(",") if part.strip()}
        tester_count = len(testers)
        if not testers:
            blockers.append("Configure dedicated BILLING_TEST_USER_IDS for sandbox and App Review purchases.")
    except ValueError:
        blockers.append("BILLING_TEST_USER_IDS includes an invalid UUID.")
    return {
        "mode": "read_only",
        "backend_commit": commit if re.fullmatch(r"[0-9a-f]{40}", commit) else "missing or invalid",
        "configuration_passed": not blockers,
        "ready_for_public_release": False,
        "configuration_blockers": blockers,
        "billing_configuration_present_only": billing_presence,
        "apple_deletion_credentials_present_only": apple_presence,
        "apple_identity_matches": apple_identity,
        "approved_product_ids_match": products == EXPECTED_PRODUCTS,
        "sandbox_tester_count": tester_count,
        "live_acceptance_not_verified_by_this_script": LIVE_GATES,
        "notes": "No credentials, account IDs or provider calls are printed. Presence does not verify credentials, purchases or Apple access revocation. This script cannot authorize publication.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-commit", help="Full reviewed release SHA")
    args = parser.parse_args()
    if args.expected_commit and not re.fullmatch(r"[0-9a-f]{40}", args.expected_commit):
        parser.error("--expected-commit must be a full 40-character lowercase SHA.")
    service, _ = launch_status.serving_service()
    result = assess(service, args.expected_commit)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["configuration_passed"] else 1)


if __name__ == "__main__":
    main()
