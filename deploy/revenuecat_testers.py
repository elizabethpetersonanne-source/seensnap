#!/usr/bin/env python3
"""One-time upgrade of the verified k1-w1 tag for controlled sandbox testing.

Default: read-only. --apply prompts privately for SeenSnap UUIDs, builds only
the committed API, and moves only the billing-sandbox tag. No migrations,
secret writes, IAM changes, public sales or production traffic changes.
"""
import argparse
from datetime import datetime, timezone
import getpass
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from time import time
from uuid import UUID
import warnings

import revenuecat_candidate as c
import rollout_existing as r
from rollout_existing import require

BASE = f"{r.SERVICE}-{c.TAG}-k1-w1"
REPO = c.IMAGE.split("@")[0]
RUNTIME_FILES = {"apps/api/app/core/config.py", "apps/api/app/api/routes/billing.py",
                 "apps/api/app/services/billing.py"}


def testers(member_profile=False):
    require(sys.stdin.isatty(), "Use an interactive terminal for tester IDs.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        if member_profile:
            value = getpass.getpass("Paste your own SeenSnap profile link or copied profile message (hidden): ")
            match = re.fullmatch(
                r"(?:[^\r\n]{1,256} on SeenSnap — )?https://seensnapalpha\.netlify\.app/profile/"
                r"([0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12})/?", value.strip())
            require(match and value.count("https://") == 1 and UUID(match[1]).int,
                    "Expected one SeenSnap profile. On your own profile, tap Share then Copy.")
            return [str(UUID(match[1]))]
        value = getpass.getpass("Paste 1–5 dedicated SeenSnap tester UUIDs, comma separated (hidden): ")
    ids = [part.strip().lower() for part in value.split(",")]
    require(1 <= len(ids) <= 5 and len(set(ids)) == len(ids)
            and all(re.fullmatch(r"[0-9a-f-]{36}", uid) and str(UUID(uid)) == uid and UUID(uid).int
                    for uid in ids), "Expected 1–5 distinct nonzero UUIDs.")
    return ids


def check_checkout(commit):
    require(re.fullmatch("[0-9a-f]{40}", commit) and r.command("git", "rev-parse", "HEAD") == commit
            and not r.command("git", "status", "--porcelain", "--untracked-files=no"),
            "Expected a clean checkout at the reviewed SHA.")
    r.command("git", "merge-base", "--is-ancestor", c.COMMIT, commit)
    changed = set(r.command("git", "diff", "--name-only", "--no-renames", c.COMMIT, commit,
                            "--", "apps/api").splitlines())
    runtime = {path for path in changed if not path.startswith("apps/api/tests/")}
    require(runtime <= RUNTIME_FILES and RUNTIME_FILES - {"apps/api/app/services/billing.py"} <= runtime,
            "Unexpected API changes or missing tester gate. Review schema and code before proceeding.")


def build(commit, suffix):
    tag = f"{REPO}:{suffix}"
    with tempfile.TemporaryDirectory(prefix="seensnap-sandbox-") as tmp:
        archive = Path(tmp) / "api.tar.gz"
        with archive.open("wb") as output:
            subprocess.run(["git", "archive", "--format=tar.gz", f"{commit}:apps/api"],
                           cwd=r.ROOT, stdout=output, check=True)
        result = r.cloud(c.PROJECT, "builds", "submit", str(archive), f"--tag={tag}", "--suppress-logs")
    require(result.get("projectId") == c.PROJECT, "Unexpected build project.")
    return r.build_image(result, REPO, tag)


def routes(service):
    return sorted((e["tag"], e.get("revisionName"), e.get("url"))
                  for e in service["status"]["traffic"] if e.get("tag"))


def check_deployed(before, service, target, image, updates):
    status = service["status"]
    require(service["metadata"]["name"] == r.SERVICE and status["url"] == f"https://{c.HOST}"
            and status["latestReadyRevisionName"] == status["latestCreatedRevisionName"] == target
            and r.traffic(service) == {c.STABLE: 100}, "Unexpected revision or user traffic.")
    require(routes(service) == [(tag, target if tag == c.TAG else rev, url)
                                for tag, rev, url in routes(before)], "Unexpected tag change.")
    r.verify_preserved_configuration(before, service, updates, image)
    r.verify_preserved_configuration(service, c.revision_view(service, target, image=image), {}, image)


def run(commit, apply=False, *, member_profile=False):
    check_checkout(commit)
    project = r.cloud(c.PROJECT, "projects", "describe", c.PROJECT)
    require(project["projectId"] == c.PROJECT and str(project["projectNumber"]) == r.PROJECT_NUMBER,
            "Unexpected Google Cloud project.")
    before = r.describe_service(c.PROJECT)
    c.check_service(before, c.secret_refs("1", "1"), BASE)
    if not apply:
        print("Read-only checks passed. No tester IDs or secret values read.")
        return
    ids = testers(member_profile)
    c.probe(BASE, "1")
    suffix = f"{c.TAG}-{commit[:12]}"
    target = f"{r.SERVICE}-{suffix}"
    print("Building reviewed sandbox API; leave this running.", flush=True)
    image = build(commit, suffix)
    current = r.describe_service(c.PROJECT)
    require(current["metadata"]["resourceVersion"] == before["metadata"]["resourceVersion"]
            and current["spec"] == before["spec"], "Service changed during build. Stop.")
    updates = {"SEENSNAP_RELEASE_COMMIT": commit, "BILLING_SANDBOX_SALES_ENABLED": "true"}
    window = {}
    if member_profile:
        deadline = int(time()) + 86400
        updates["BILLING_SANDBOX_MEMBER_ID"] = ids[0]
        updates["BILLING_SANDBOX_MEMBER_UNTIL"] = str(deadline)
        window["member_test_ends_utc"] = datetime.fromtimestamp(deadline, timezone.utc).isoformat()
    else:
        updates["BILLING_TEST_USER_IDS"] = ",".join(ids)
    updates["BILLING_ENABLED"] = "false"
    flags = "^|^" + "|".join(f"{key}={value}" for key, value in updates.items())
    r.cloud_action(c.PROJECT, "run", "deploy", r.SERVICE, f"--region={r.REGION}", f"--image={image}",
                   "--no-traffic", f"--tag={c.TAG}", f"--revision-suffix={suffix}",
                   f"--update-env-vars={flags}")
    check_deployed(before, r.describe_service(c.PROJECT), target, image, updates)
    c.probe(target, "1", commit=commit)
    check_deployed(before, r.describe_service(c.PROJECT), target, image, updates)
    print(json.dumps({"revision": target, "traffic": {c.STABLE: 100}, "public_sales": False,
                      "sandbox_testers": len(ids), **window, "synthetic_webhook": "passed",
                      "provider_delivery_and_purchases": "not verified"}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--expected-commit", required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--member-profile", action="store_true",
                        help="Use your own complimentary member profile in the sandbox for 24 hours.")
    args = parser.parse_args()
    os.environ.update(CLOUDSDK_CORE_LOG_HTTP="false", CLOUDSDK_CORE_DISABLE_FILE_LOGGING="true")
    try:
        run(args.expected_commit, args.apply, member_profile=args.member_profile)
    except (Exception, KeyboardInterrupt) as error:
        detail = str(error) if isinstance(error, RuntimeError) else type(error).__name__
        sys.exit(f"STOPPED: {detail} Inspect the sandbox tag and traffic. Do not promote.")
