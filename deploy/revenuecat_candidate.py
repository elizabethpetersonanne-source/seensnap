#!/usr/bin/env python3
"""Configure only SeenSnap's tagged, sales-disabled RevenueCat candidate.

Pass numeric Secret Manager versions, never credentials. Preflight is read-only.
--apply also reads the webhook token in memory for a synthetic TEST event; it
does not read the provider API key, change IAM, run migrations or promote traffic.
"""
import argparse
import base64
import copy
import http.client
import json
import os
import re
import subprocess
import sys

import rollout_existing as r
from rollout_existing import require

PROJECT = "seensnap-staging"
RUNNER = "seensnap-api-runner@seensnap-staging.iam.gserviceaccount.com"
STABLE = "seensnap-api-staging-beta-076568566f-1796004182"
SOURCE_TAG = "beta-d38fff39cf-1797541115"
SOURCE = "seensnap-api-staging-" + SOURCE_TAG
COMMIT = "d38fff39cfdc588817c8cb6da7b18c5e6703aaa2"
IMAGE = ("us-central1-docker.pkg.dev/seensnap-staging/seensnap/seensnap-api@"
         "sha256:4c40ea9ef0fe51b31689c99448632ccdb08c573711809f0566f3f0cd1c31fff9")
HOST = "seensnap-api-staging-7znwtd6zta-uc.a.run.app"
TAG = "billing-sandbox"
TEST_HOST = f"{TAG}---{HOST}"
WEBHOOK = "/api/v1/billing/revenuecat"
APP_ID = "app8109ca8e23"
API_KEY = "seensnap-revenuecat-api-key"
TOKEN = "seensnap-revenuecat-webhook-token"
FLAGS = {
    "BILLING_ENABLED": "false",
    "BETA_PREMIUM_AUTO_GRANT": "false",
    "REVENUECAT_APP_ID": APP_ID,
    "PREMIUM_PRODUCT_IDS": "com.seensnap.premium.monthly,com.seensnap.premium.annual",
}
SAFETY = {"AGE_ELIGIBILITY_ENFORCED": "true", "MODERATION_IMAGE_PROVIDER": "vision",
          "MODERATION_IMAGE_PROJECT": PROJECT}


def secret_refs(key_version, token_version):
    refs = {"REVENUECAT_SECRET_API_KEY": (API_KEY, key_version),
            "REVENUECAT_WEBHOOK_TOKEN": (TOKEN, token_version)}
    for name, version in refs.values():
        require(re.fullmatch(r"[1-9][0-9]{0,9}", version), "Use positive numeric secret versions.")
        secret = r.cloud(PROJECT, "secrets", "describe", name)
        require(secret.get("labels", {}).get("provisioner") == "seensnap-revenuecat-v1",
                "Both secrets must be managed by revenuecat_secrets.py.")
        info = r.cloud(PROJECT, "secrets", "versions", "describe", version, f"--secret={name}")
        require(info.get("state") == "ENABLED" and info.get("name") in {
            f"projects/{project}/secrets/{name}/versions/{version}" for project in (PROJECT, r.PROJECT_NUMBER)
        }, "Expected an enabled, pinned secret version in SeenSnap.")
    return refs


def revision_view(service, name, *, image=IMAGE):
    rev = r.cloud(PROJECT, "run", "revisions", "describe", name, f"--region={r.REGION}")
    meta = rev["metadata"]
    require(meta["name"] == name and meta["labels"]["serving.knative.dev/service"] == r.SERVICE,
            "Unexpected revision identity.")
    require(rev["spec"]["containers"][0]["image"] == image, "Unexpected candidate image.")
    return {**service, "spec": {"template": {"spec": rev["spec"],
            "metadata": {"annotations": meta.get("annotations", {})}}}}


def check_service(service, refs, target):
    """Accept only the exact source or a completed, identical rerun."""
    status = service["status"]
    require(service["metadata"]["name"] == r.SERVICE and status["url"] == f"https://{HOST}"
            and r.traffic(service) == {STABLE: 100}, "Service or live traffic changed; stop.")
    require(status["latestReadyRevisionName"] == status["latestCreatedRevisionName"] == target,
            "Unexpected or unfinished revision; do not replace it.")
    for tag, name in ((SOURCE_TAG, SOURCE), (TAG, target)):
        entries = [e for e in status["traffic"] if e.get("tag") == tag]
        if tag == TAG and target == SOURCE:
            require(not entries, "Existing billing tag belongs to another revision.")
        else:
            require(len(entries) == 1 and entries[0].get("revisionName") == name
                    and entries[0].get("url") == f"https://{tag}---{HOST}",
                    "Unexpected candidate tag or URL.")

    source = revision_view(service, SOURCE)
    spec = source["spec"]["template"]["spec"]
    env = {e["name"]: e for e in spec["containers"][0]["env"]}
    require(spec.get("containerConcurrency") == 4 and spec.get("serviceAccountName") == RUNNER and all(
        env.get(k, {}).get("value") == v for k, v in {**SAFETY, "SEENSNAP_RELEASE_COMMIT": COMMIT}.items()
    ), "Source safety settings, concurrency or release changed.")
    require(not (set(FLAGS) | set(refs) | {"BILLING_TEST_USER_IDS", "BILLING_SANDBOX_SALES_ENABLED",
                 "BILLING_SANDBOX_MEMBER_ID", "BILLING_SANDBOX_MEMBER_UNTIL"}) & env.keys(),
            "Source contains existing billing settings; inspect before proceeding.")
    r.verify_serving_baseline(PROJECT, source, SAFETY)
    # Compare *all* other environment entries and runtime settings with the
    # immutable source. Secret references must match by name AND version.
    if target != SOURCE:
        source = copy.deepcopy(source)
        source["spec"]["template"]["spec"]["containers"][0]["env"].extend(
            {"name": key, "valueFrom": {"secretKeyRef": {"name": name, "key": version}}}
            for key, (name, version) in refs.items())
    r.verify_preserved_configuration(source, service, FLAGS if target != SOURCE else {}, IMAGE)
    if target != SOURCE:
        r.verify_preserved_configuration(service, revision_view(service, target), {}, IMAGE)


def request(path, token=None):
    # The destination cannot come from a CLI argument, a redirect, or even a
    # service response. HTTPSConnection never follows redirects.
    conn = http.client.HTTPSConnection(TEST_HOST, timeout=20)
    try:
        if path == WEBHOOK:
            body = json.dumps({"event": {"id": "seensnap-config-check", "type": "TEST", "app_id": APP_ID}})
            headers = {"Content-Type": "application/json"}
            if token:
                headers["Authorization"] = f"Bearer {token}"
            conn.request("POST", path, body, headers)
        else:
            conn.request("GET", path)
        response = conn.getresponse()
        return response.status, json.load(response) if response.status == 200 else None
    finally:
        conn.close()


def probe(target, token_version, *, commit=COMMIT):
    r.probe(f"https://{TEST_HOST}")
    status, health = request("/health")
    require(status == 200 and health.get("commit") == commit and health.get("revision") == target,
            "Tagged URL did not serve the expected revision.")
    require(request(WEBHOOK)[0] == 401, "Webhook did not reject a missing credential.")
    result = subprocess.run([
        "gcloud", "secrets", "versions", "access", token_version, f"--secret={TOKEN}",
        f"--project={PROJECT}", "--format=get(payload.data)", "--quiet",
    ], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30,
        env={**os.environ, "CLOUDSDK_CORE_LOG_HTTP": "false", "CLOUDSDK_CORE_DISABLE_FILE_LOGGING": "true"})
    require(result.returncode == 0, "Cannot read the pinned webhook token for the authenticated test.")
    token = base64.b64decode(result.stdout.strip(), altchars=b"-_", validate=True).decode("ascii")
    require(re.fullmatch(r"[A-Za-z0-9_-]{48,128}", token) and not token.startswith(("sk_", "appl_", "test_")),
            "Expected a separate, raw, URL-safe webhook token.")
    require(request(WEBHOOK, token) == (200, {"received": True}), "Authenticated TEST failed.")


def run(key_version, token_version, apply=False, expected_commit=None):
    if apply:
        require(expected_commit and expected_commit == r.command("git", "rev-parse", "HEAD")
                and not r.command("git", "status", "--porcelain", "--untracked-files=no"),
                "--apply needs a clean checkout at --expected-commit.")
    project = r.cloud(PROJECT, "projects", "describe", PROJECT)
    require(project["projectId"] == PROJECT and str(project["projectNumber"]) == "451179869201",
            "Unexpected Google Cloud project.")
    refs = secret_refs(key_version, token_version)
    suffix = f"{TAG}-k{key_version}-w{token_version}"
    target = f"{r.SERVICE}-{suffix}"
    service = r.describe_service(PROJECT)
    existing = service["status"]["latestReadyRevisionName"] == target
    check_service(service, refs, target if existing else SOURCE)
    if not apply:
        print("Read-only checks passed. No credential values read, no cloud changes.")
        return
    if not existing:
        # A comma is part of the two-product value, not an env var separator.
        flags = "^|^" + "|".join(f"{key}={value}" for key, value in FLAGS.items())
        secrets = ",".join(f"{key}={name}:{version}" for key, (name, version) in refs.items())
        current = r.describe_service(PROJECT)
        require(current["spec"] == service["spec"] and current["metadata"]["resourceVersion"]
                == service["metadata"]["resourceVersion"], "Service changed during preflight.")
        print("Adding the tagged RevenueCat revision with sales off and no production traffic.", flush=True)
        r.cloud_action(PROJECT, "run", "deploy", r.SERVICE, f"--region={r.REGION}", f"--image={IMAGE}",
                       "--no-traffic", f"--tag={TAG}", f"--revision-suffix={suffix}",
                       f"--update-env-vars={flags}", f"--update-secrets={secrets}")
        check_service(r.describe_service(PROJECT), refs, target)
    probe(target, token_version)
    check_service(r.describe_service(PROJECT), refs, target)
    print(json.dumps({"revision": target, "traffic": {STABLE: 100}, "billing_enabled": False,
                      "promotion": "not performed", "webhook_url": f"https://{TEST_HOST}{WEBHOOK}",
                      "synthetic_webhook": "passed", "provider_delivery_and_purchases": "not verified"}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--api-key-version", required=True)
    parser.add_argument("--webhook-token-version", required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--expected-commit")
    args = parser.parse_args()
    run(args.api_key_version, args.webhook_token_version, args.apply, args.expected_commit)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Interrupted. Inspect the tagged revision before rerunning; do not promote.")
    except Exception as error:
        # Never dump HTTP bodies, gcloud output or secret-bearing exceptions.
        detail = str(error) if isinstance(error, RuntimeError) else type(error).__name__
        sys.exit(f"STOPPED: {detail} Inspect the tagged revision before retrying; do not promote.")
