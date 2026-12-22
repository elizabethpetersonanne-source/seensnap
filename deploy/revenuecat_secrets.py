#!/usr/bin/env python3
"""Provision the two SeenSnap staging RevenueCat secrets from a private TTY.

Read-only by default. --apply creates missing secrets; --grant-api-access
also grants their runtime identity access. Never rotates, deploys, or turns
on sales. Generate the webhook token directly into Secret Manager; never print it.
"""

import argparse
import getpass
import json
import os
import re
import secrets
import subprocess
import sys
import warnings

PROJECT = "seensnap-staging"
NUMBER = "451179869201"
SERVICE = "seensnap-api-staging"
RUNNER = "seensnap-api-runner@seensnap-staging.iam.gserviceaccount.com"
ROLE = "roles/secretmanager.secretAccessor"
API = "seensnap-revenuecat-api-key"
TOKEN = "seensnap-revenuecat-webhook-token"
LABEL = "seensnap-revenuecat-v1"


class Stop(Exception):
    """Only fixed, non-sensitive messages may be reported to the terminal."""


def cloud(*args, payload=None):
    # No secret in argv, environment, SDK logs, temp files, or diagnostics.
    result = subprocess.run(
        ["gcloud", *args, f"--project={PROJECT}", "--quiet", "--format=json"],
        input=payload, capture_output=True, timeout=90,
        env={**os.environ, "CLOUDSDK_CORE_LOG_HTTP": "false",
             "CLOUDSDK_CORE_DISABLE_FILE_LOGGING": "true"},
    )
    if result.returncode:
        raise Stop(f"gcloud {' '.join(args[:2])} failed. Check permissions and rerun read-only.")
    # Ignore mutation output. Confirm using fresh metadata reads instead.
    if payload is None and args[1] != "add-iam-policy-binding":
        return json.loads(result.stdout)


def verify_target():
    project = cloud("projects", "describe", PROJECT)
    if project.get("projectId") != PROJECT or str(project.get("projectNumber")) != NUMBER:
        raise Stop("Unexpected Google Cloud project.")
    service = cloud("run", "services", "describe", SERVICE, "--region=us-central1")
    if (service["metadata"]["name"] != SERVICE
            or service["spec"]["template"]["spec"].get("serviceAccountName") != RUNNER):
        raise Stop("Unexpected Cloud Run service or runtime account.")


def inventory():
    existing = {}
    for secret in cloud("secrets", "list"):
        name = secret["name"].rsplit("/", 1)[-1]
        if name not in (API, TOKEN):
            continue
        paths = {f"projects/{project}/secrets/{name}" for project in (NUMBER, PROJECT)}
        if (secret["name"] not in paths or name in existing
                or secret.get("labels", {}).get("provisioner") != LABEL):
            raise Stop(f"{name}: unmanaged secret already exists; inspect it manually.")
        versions = cloud("secrets", "versions", "list", name)
        if (len(versions) != 1 or versions[0]["name"] not in {p + "/versions/1" for p in paths}
                or versions[0]["state"] != "ENABLED"):
            raise Stop(f"{name}: expected a single enabled version 1; inspect before proceeding.")
        existing[name] = 1
    return existing


def prompt_key():
    if not sys.stdin.isatty():
        raise Stop("Use an interactive Cloud Shell terminal, not a pipe.")
    print("Use Copy on SeenSnap's RevenueCat V1 key. Paste once and press Enter. "
          "Input is hidden. Ctrl+C cancels.", flush=True)
    try:
        # Do not fall back to visible input, even on a disconnected terminal.
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            value = getpass.getpass("Paste V1 key once: ").strip()
            if value.count("sk_") > 1:
                raise Stop("More than one key detected. Nothing written. "
                           "Run again and paste the key only once.")
            if not re.fullmatch(r"sk_[A-Za-z0-9_-]{20,200}", value):
                raise Stop("Expected one complete RevenueCat secret key starting with sk_. "
                           "Nothing written. Copy the full key, not a masked preview.")
    except KeyboardInterrupt:
        raise Stop("Key entry cancelled. Nothing written. Rerun with the same key.") from None
    except EOFError:
        raise Stop("Terminal input ended before key entry. Nothing written. "
                   "Rerun the command on its own in Cloud Shell.") from None
    except (getpass.GetPassWarning, OSError, UnicodeError):
        raise Stop("Could not read hidden input safely. Nothing written. "
                   "Open a fresh Cloud Shell terminal and rerun.") from None
    return value.encode("ascii")


def provision(*, apply, grant):
    verify_target()
    existing = inventory()
    missing = [name for name in (API, TOKEN) if name not in existing]
    print(f"Verified {PROJECT} and {RUNNER}.")
    print("Missing:", ", ".join(missing) or "none", flush=True)
    if not apply:
        print("Read-only. Use --apply to create missing secrets; add --grant-api-access for runtime access.")
        return
    # A partial run reuses only helper-managed version 1. The two credentials
    # are independent: the RevenueCat API key must never be the webhook header.
    for name in missing:
        payload = prompt_key() if name == API else secrets.token_hex(32).encode("ascii")
        print(f"Creating {name} in Secret Manager...", flush=True)
        cloud("secrets", "create", name, "--data-file=-", "--replication-policy=automatic",
              f"--labels=provisioner={LABEL}", payload=payload)
        del payload
    versions = inventory()
    if set(versions) != {API, TOKEN}:
        raise Stop("Both versions could not be confirmed; rerun read-only.")
    if grant:
        verify_target()
        for name in versions:
            cloud("secrets", "add-iam-policy-binding", name, f"--member=serviceAccount:{RUNNER}",
                  f"--role={ROLE}", "--condition=None")
    print(json.dumps({"secret_versions": versions, "runtime_grants_applied": grant}))
    # RevenueCat GET /subscribers/{id} creates a customer if missing.
    print("No deployment. Verify the v1 key during authorized signed-in sandbox testing.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--grant-api-access", action="store_true")
    args = parser.parse_args()
    if args.grant_api_access and not args.apply:
        parser.error("--grant-api-access requires --apply")
    try:
        provision(apply=args.apply, grant=args.grant_api_access)
    except Stop as exc:
        sys.exit(f"STOPPED: {exc}")
    except (Exception, KeyboardInterrupt):
        sys.exit("STOPPED: Unable to finish provisioning. Inspect state with a read-only run.")


if __name__ == "__main__":
    main()
