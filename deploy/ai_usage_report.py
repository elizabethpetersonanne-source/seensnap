#!/usr/bin/env python3
"""Read-only token/latency economics summary. No prompt or response content.

Default output is aggregate. --per-account adds irreversible short hashes of
opaque account UUIDs, never emails/names. Counts are measured; monetary values
are estimates from optional operator-supplied rates, not actual Cloud Billing.
"""
import argparse
from collections import defaultdict
import hashlib
import json
import math
import re
from pathlib import Path
import subprocess
import sys
from uuid import UUID

TOKEN_KEYS = ("input_tokens", "output_tokens", "cached_input_tokens", "thinking_tokens", "tool_input_tokens", "total_tokens")
RATE_KEYS = ("input_per_million", "cached_input_per_million", "output_per_million", "thinking_per_million", "tool_input_per_million")


def valid_uuid(value):
    try:
        return str(UUID(str(value)))
    except (TypeError, ValueError, AttributeError):
        return None


def count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 10**12 else None


def read_events(entries):
    seen = set()
    for entry in entries:
        event = entry.get("jsonPayload", entry)
        if "textPayload" in entry:
            try:
                event = json.loads(entry["textPayload"])
            except (TypeError, ValueError):
                continue
        if not isinstance(event, dict) or event.get("event") != "ai_provider_usage":
            continue
        call_id = valid_uuid(event.get("call_id"))
        if not call_id or call_id in seen:
            continue
        seen.add(call_id)
        yield event


def estimated_cost(event, rates):
    tokens = event.get("tokens")
    rate = rates.get(f"{event.get('provider')}/{event.get('model')}")
    if not isinstance(tokens, dict) or not isinstance(rate, dict):
        return None
    values = [count(tokens.get(key)) for key in TOKEN_KEYS[:-1]]
    if any(value is None for value in values):
        return None
    incoming, output, cached, thinking, tools = values
    if cached > incoming:
        return None
    units = [incoming - cached, cached, output, thinking, tools]
    cost = 0.0
    for amount, key in zip(units, RATE_KEYS):
        if not amount:
            continue
        price = rate.get(key)
        if isinstance(price, bool) or not isinstance(price, (int, float)) or not math.isfinite(price) or price < 0:
            return None
        cost += amount * price / 1_000_000
    if rate.get("currency") != "USD":
        return None
    return cost


def summarize(entries, rates=None, *, per_account=False):
    rates = rates or {}
    groups, accounts, purposes, user_ids = {}, {}, defaultdict(int), set()
    def new():
        return {"calls": 0, "errors": 0, "calls_with_missing_usage": 0, "tokens": {k: 0 for k in TOKEN_KEYS},
            "estimated_usd_known_calls": 0.0, "calls_without_cost_estimate": 0, "_latencies": [], "_requests": set()}
    events = list(read_events(entries))
    for event in events:
        provider = event.get("provider") if event.get("provider") in {"vertex", "openai", "anthropic", "unconfigured"} else "unknown"
        model = event.get("model")
        if not isinstance(model, str) or not re.fullmatch(r"[A-Za-z0-9._/-]{1,128}", model): model = "unknown"
        identity = valid_uuid(event.get("account_id"))
        if identity: user_ids.add(identity)
        group = groups.setdefault(f"{provider}/{model}", new())
        targets = [group]
        if per_account:
            key = hashlib.sha256(identity.encode()).hexdigest()[:16] if identity else "shared_catalog"
            targets.append(accounts.setdefault(key, new()))
        purpose = event.get("purpose")
        purposes[purpose if purpose in {"interpretation", "schema_repair", "relevance", "refinement", "catalog_enrichment"} else "unknown"] += 1
        tokens = event.get("tokens") if isinstance(event.get("tokens"), dict) else {}
        cost = estimated_cost(event, rates)
        for target in targets:
            target["calls"] += 1
            target["errors"] += int(event.get("status") != "success")
            target["calls_with_missing_usage"] += int(not event.get("usage_available") or count(tokens.get("input_tokens")) is None or count(tokens.get("output_tokens")) is None)
            for key in TOKEN_KEYS:
                target["tokens"][key] += count(tokens.get(key)) or 0
            if cost is None: target["calls_without_cost_estimate"] += 1
            else: target["estimated_usd_known_calls"] += cost
            latency = count(event.get("latency_ms"))
            if latency is not None: target["_latencies"].append(latency)
            request_id = valid_uuid(event.get("request_id"))
            if request_id: target["_requests"].add(request_id)
    for group in [*groups.values(), *accounts.values()]:
        times = sorted(group.pop("_latencies"))
        group["p95_provider_ms"] = times[math.ceil(len(times) * .95) - 1] if times else None
        group["distinct_requests"] = len(group.pop("_requests"))
        group["estimated_usd_known_calls"] = round(group["estimated_usd_known_calls"], 6) if group["calls_without_cost_estimate"] < group["calls"] else None
        group["cost_estimate_complete"] = group["calls_without_cost_estimate"] == 0
    result = {"provider_calls": len(events), "distinct_accounts": len(user_ids), "by_model": groups,
        "by_purpose": dict(purposes),
        "cost_basis": "Token-based estimate only when reviewed USD rates are provided; never an actual billed amount.",
        "limitations": "Log sample only. Missing usage/errors may still incur charges. Shared catalog cost is separate from personal Concierge. Excludes cache storage, discounts, taxes and other cloud costs; reconcile with Cloud Billing export."}
    if per_account: result["by_account_hash"] = accounts
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--logs", type=Path, help="Offline Cloud Logging JSON export (otherwise read gcloud)")
    parser.add_argument("--rates", type=Path, help="Reviewed model-rate JSON; omit to report tokens only")
    parser.add_argument("--freshness", default="24h")
    parser.add_argument("--limit", type=int, default=10000)
    parser.add_argument("--per-account", action="store_true", help="Include account hash breakdown; protect report access")
    args = parser.parse_args(argv)
    if args.limit < 1 or args.limit > 100000:
        parser.error("--limit must be between 1 and 100000")
    rates = json.loads(args.rates.read_text()) if args.rates else {}
    if not isinstance(rates, dict): parser.error("Rate file must be a JSON object keyed by provider/model")
    if args.logs:
        entries = json.loads(args.logs.read_text())
    else:
        query = ('resource.type="cloud_run_revision" AND resource.labels.service_name="seensnap-api-staging" '
                 'AND (jsonPayload.event="ai_provider_usage" OR textPayload:"ai_provider_usage")')
        response = subprocess.run(["gcloud", "logging", "read", query, "--project=seensnap-staging",
            f"--freshness={args.freshness}", f"--limit={args.limit}", "--format=json", "--quiet"],
            capture_output=True, text=True)
        if response.returncode:
            raise SystemExit("Could not read Cloud Logging. Check project permissions and try again.")
        entries = json.loads(response.stdout)
    if not isinstance(entries, list): parser.error("Log input must be a JSON array")
    report = summarize(entries, rates, per_account=args.per_account)
    report["sample_limit"] = args.limit
    report["possibly_truncated"] = len(entries) >= args.limit
    report["requested_window"] = args.freshness if not args.logs else "offline export"
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
