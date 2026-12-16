"""Privacy-safe provider metering. No prompts, titles, responses or credentials.

Structured stdout is collected by Cloud Logging. There is no database write or
network export in this path, and log handler failures must not fail a search.
Token counts are measured; money is not. Reconcile cost with Cloud Billing.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
import re
import sys
import time
from uuid import UUID, uuid4

import httpx

logger = logging.getLogger("seensnap.ai_usage")
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
logger.propagate = False
_personal = ContextVar("ai_usage_personal", default=None)
_call = ContextVar("ai_usage_call", default=None)
PURPOSES = {"interpretation", "schema_repair", "relevance", "refinement", "catalog_enrichment"}


def safe_uuid(value):
    try:
        return str(UUID(str(value)))
    except (TypeError, ValueError, AttributeError):
        return None


@contextmanager
def personal_usage(user_id, purpose="interpretation"):
    token = _personal.set({"account_id": safe_uuid(user_id),
                           "purpose": purpose if purpose in PURPOSES else "interpretation"})
    try:
        yield
    finally:
        _personal.reset(token)


def _count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 10**12 else None


def vertex_tokens(payload):
    """Allowlist counters; never retain the provider payload or nested metadata."""
    usage = payload.get("usageMetadata") if isinstance(payload, dict) else None
    if not isinstance(usage, dict) or not any(_count(usage.get(key)) is not None for key in (
        "promptTokenCount", "candidatesTokenCount", "cachedContentTokenCount", "thoughtsTokenCount", "toolUsePromptTokenCount", "totalTokenCount"
    )):
        return None
    result = {
        "input_tokens": _count(usage.get("promptTokenCount")),
        "output_tokens": _count(usage.get("candidatesTokenCount")),
        "cached_input_tokens": _count(usage.get("cachedContentTokenCount", 0)),
        "thinking_tokens": _count(usage.get("thoughtsTokenCount", 0)),
        "tool_input_tokens": _count(usage.get("toolUsePromptTokenCount", 0)),
        "total_tokens": _count(usage.get("totalTokenCount")),
    }
    return result if any(value is not None for value in result.values()) else None


def capture_vertex_usage(payload):
    current = _call.get()
    if current is not None:
        current["tokens"] = vertex_tokens(payload)


def _error(error):
    if isinstance(error, (httpx.TimeoutException, TimeoutError)):
        return "timeout"
    if isinstance(error, httpx.HTTPStatusError):
        status = error.response.status_code
        return "authentication" if status in (401, 403) else "rate_limited" if status == 429 else "http_error"
    if isinstance(error, httpx.HTTPError):
        return "network"
    if isinstance(error, (ValueError, KeyError, IndexError, TypeError)):
        return "invalid_response"
    return "provider_failure"


@contextmanager
def observe_call(provider, model):
    from app.services.concierge_runtime import usage_context
    context = usage_context()
    identity = _personal.get() or {}
    record = {"event": "ai_provider_usage", "schema_version": 1,
        "occurred_at": datetime.now(timezone.utc).isoformat(), "call_id": str(uuid4()),
        "request_id": safe_uuid(context.get("request_id")), "attempt": context.get("attempt", 1),
        "account_id": identity.get("account_id"),
        "purpose": identity.get("purpose", "catalog_enrichment"),
        "provider": provider if provider in {"vertex", "openai", "anthropic"} else "unconfigured",
        "model": model if isinstance(model, str) and re.fullmatch(r"[A-Za-z0-9._/-]{1,128}", model) else "unknown",
        "tokens": None, "status": "success", "error_category": None}
    started = time.monotonic()
    token = _call.set(record)
    try:
        yield
    except Exception as error:
        record["status"], record["error_category"] = "error", _error(error)
        raise
    finally:
        record["latency_ms"] = max(0, round((time.monotonic() - started) * 1000))
        record["usage_available"] = record["tokens"] is not None
        _call.reset(token)
        try:
            logger.info(json.dumps(record, separators=(",", ":")))
        except Exception:
            pass  # Observability must never hold up or change a user's response.
