#!/usr/bin/env python3
"""Read-only serving configuration and request timing summary. No secret reads."""
import json
import math
from collections import defaultdict
from urllib.parse import urlsplit

import rollout_existing as rollout

PROJECT = "seensnap-staging"


def summary(service, entries):
    container = service["spec"]["template"]["spec"]["containers"][0]
    env = {item["name"]: item for item in container.get("env", [])}
    # Explicit public config allowlist; never dump the full service environment.
    public = ("SEENSNAP_RELEASE_COMMIT", "CONCIERGE_AI_PROVIDER", "CONCIERGE_AI_MODEL",
              "CONCIERGE_AI_LOCATION", "BILLING_ENABLED", "BETA_PREMIUM_AUTO_GRANT",
              "AGE_ELIGIBILITY_ENFORCED", "MODERATION_IMAGE_PROVIDER", "MODERATION_IMAGE_PROJECT")
    config = {name: env.get(name, {}).get("value", "secret reference" if
              env.get(name, {}).get("valueFrom") else "unset; code default applies") for name in public}
    credentials = {name: bool(env.get(name, {}).get("value") or env.get(name, {}).get("valueFrom"))
        for name in ("REVENUECAT_SECRET_API_KEY", "REVENUECAT_WEBHOOK_TOKEN", "REVENUECAT_APP_ID", "PREMIUM_PRODUCT_IDS")}
    grouped = defaultdict(list)
    for entry in entries:
        request = entry.get("httpRequest") or {}
        path = urlsplit(request.get("requestUrl", "")).path
        group = ("Swipe/Preview" if path == "/api/v1/titles/recommendations/feed" else
                 "For You" if path == "/api/v1/titles/recommendations/for-me" else
                 "My Picks" if path.startswith("/api/v1/me/picks/") else
                 "Discover rails" if path.startswith("/api/v1/discover/") else None)
        if not group:
            continue
        try:
            grouped[group].append((float(request["latency"].removesuffix("s")), int(request["status"])))
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
    stats = {}
    for name, rows in grouped.items():
        times = sorted(seconds for seconds, _ in rows)
        stats[name] = {"samples": len(rows), "p50_seconds": round(times[math.ceil(len(times)*.5)-1], 3),
                       "p95_seconds": round(times[math.ceil(len(times)*.95)-1], 3),
                       "server_errors": sum(status >= 500 for _, status in rows)}
    return {"configuration": config, "billing_configuration_present_only": credentials,
            "concurrency": service["spec"]["template"]["spec"].get("containerConcurrency"),
            "traffic": rollout.traffic(service), "recent_request_timings": stats,
            "notes": "Read-only. Configuration presence is not purchase verification. Timings are the latest available sample, not device rendering or a controlled benchmark."}


def serving_service():
    """Read only the single serving revision, never an unpromoted template."""
    project = rollout.cloud(PROJECT, "projects", "describe", PROJECT)
    rollout.require(str(project.get("projectNumber")) == rollout.PROJECT_NUMBER, "Unexpected project.")
    service = rollout.describe_service(PROJECT)
    revisions = list(rollout.traffic(service))
    rollout.require(len(revisions) == 1, "Split traffic: inspect each serving revision separately.")
    revision = rollout.cloud(PROJECT, "run", "revisions", "describe", revisions[0], f"--region={rollout.REGION}")
    # The service template could describe an unpromoted candidate. Report the
    # immutable revision actually serving users instead.
    service = {**service, "spec": {"template": {"spec": revision["spec"]}}}
    return service, revisions


def main():
    service, revisions = serving_service()
    # Cloud Run request logs only; no application prompts or account payloads.
    revision_filter = " OR ".join(f'resource.labels.revision_name="{name}"' for name in revisions)
    query = (f'resource.type="cloud_run_revision" AND resource.labels.service_name="{rollout.SERVICE}" '
             f'AND ({revision_filter}) AND httpRequest.requestMethod:*')
    raw = rollout.command("gcloud", "logging", "read", query, f"--project={PROJECT}",
                          "--freshness=2h", "--limit=500", "--format=json", "--quiet")
    entries = json.loads(raw)
    rollout.require(isinstance(entries, list), "Unexpected request log response.")
    print(json.dumps(summary(service, entries), indent=2))


if __name__ == "__main__":
    main()
