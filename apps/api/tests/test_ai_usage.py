import importlib.util
import json
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from app.core.config import settings
from app.services import ai_usage, concierge
from app.services.concierge_runtime import request_runtime


@pytest.fixture
def recorded(monkeypatch):
    lines = []
    monkeypatch.setattr(ai_usage.logger, "info", lambda value: lines.append(json.loads(value)))
    return lines


def test_usage_allowlist_rejects_invalid_counters_and_never_keeps_raw_payload():
    payload = {"usageMetadata": {"promptTokenCount": 200, "candidatesTokenCount": 30,
        "cachedContentTokenCount": 50, "thoughtsTokenCount": 10, "toolUsePromptTokenCount": 5,
        "totalTokenCount": 245, "raw_prompt": "PRIVATE", "promptTokensDetails": ["PRIVATE"]},
        "candidates": [{"text": "PRIVATE"}]}
    assert ai_usage.vertex_tokens(payload) == {"input_tokens": 200, "output_tokens": 30,
        "cached_input_tokens": 50, "thinking_tokens": 10, "tool_input_tokens": 5, "total_tokens": 245}
    assert ai_usage.vertex_tokens({"usageMetadata": {}}) is None
    result = ai_usage.vertex_tokens({"usageMetadata": {"promptTokenCount": True, "candidatesTokenCount": 5,
        "thoughtsTokenCount": -1, "cachedContentTokenCount": "999"}})
    assert result["input_tokens"] is None and result["thinking_tokens"] is None and result["cached_input_tokens"] is None


def fake_vertex(monkeypatch, payload, *, failure=None):
    monkeypatch.setattr(settings, "concierge_ai_provider", "vertex")
    monkeypatch.setattr(settings, "concierge_ai_model", "test-model")
    monkeypatch.setattr(settings, "concierge_ai_project", "private-project")
    monkeypatch.setattr(concierge, "_vertex_access_token", lambda: "PRIVATE_ACCESS_TOKEN")
    class Response:
        def raise_for_status(self):
            if failure: raise failure
        def json(self): return payload
    class Client:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def post(self, *args, **kwargs): return Response()
    monkeypatch.setattr(concierge.httpx, "Client", Client)


def test_real_vertex_boundary_meters_parse_failures_without_content(recorded, monkeypatch):
    uid, request_id = uuid4(), uuid4()
    fake_vertex(monkeypatch, {"usageMetadata": {"promptTokenCount": 200, "candidatesTokenCount": 30, "totalTokenCount": 230},
        "candidates": [{"content": {"parts": [{"text": "PRIVATE_NON_JSON_RESPONSE"}]}}]})
    with request_runtime(request_id, attempt=3), ai_usage.personal_usage(uid, "schema_repair"):
        with pytest.raises(ValueError): concierge._call_configured_model("PRIVATE_PROMPT", context_summary="PRIVATE_RATINGS")
    event = recorded[0]
    assert event["account_id"] == str(uid) and event["request_id"] == str(request_id)
    assert event["attempt"] == 3 and event["purpose"] == "schema_repair"
    assert event["tokens"]["input_tokens"] == 200 and event["tokens"]["output_tokens"] == 30
    assert event["status"] == "error" and event["error_category"] == "invalid_response"
    assert event["latency_ms"] >= 0
    assert "PRIVATE" not in json.dumps(event) and "private-project" not in json.dumps(event)


def test_provider_errors_are_categorized_without_raw_exception_or_fake_zero_usage(recorded, monkeypatch):
    failure = httpx.HTTPStatusError("PRIVATE_BILLING_DETAIL", request=httpx.Request("POST", "https://provider.invalid/?key=SECRET"), response=httpx.Response(429))
    fake_vertex(monkeypatch, {}, failure=failure)
    with pytest.raises(httpx.HTTPStatusError): concierge._call_configured_model("PRIVATE")
    assert recorded[0]["error_category"] == "rate_limited"
    assert recorded[0]["tokens"] is None and recorded[0]["usage_available"] is False
    assert recorded[0]["account_id"] is None and recorded[0]["purpose"] == "catalog_enrichment"
    assert "PRIVATE" not in json.dumps(recorded) and "SECRET" not in json.dumps(recorded)


def test_personal_context_resets_and_logging_failure_cannot_fail_search(recorded, monkeypatch):
    with ai_usage.personal_usage(uuid4(), "refinement"):
        with ai_usage.observe_call("vertex", "test-model"): pass
    with ai_usage.observe_call("vertex", "test-model"): pass
    assert recorded[0]["account_id"] is not None and recorded[1]["account_id"] is None
    monkeypatch.setattr(ai_usage.logger, "info", lambda *_: (_ for _ in ()).throw(OSError("logger unavailable")))
    fake_vertex(monkeypatch, {"candidates": [{"content": {"parts": [{"text": '{"result":"ok"}'}]}}]})
    assert concierge._call_configured_model("request") == {"result": "ok"}


def report_module():
    path = Path(__file__).resolve().parents[3] / "deploy/ai_usage_report.py"
    spec = importlib.util.spec_from_file_location("ai_usage_report", path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def test_report_deduplicates_and_reports_unknown_cost_and_anonymous_account_hashes(recorded):
    uid = uuid4()
    with ai_usage.personal_usage(uid):
        with ai_usage.observe_call("vertex", "test-model"):
            ai_usage.capture_vertex_usage({"usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 20,
                "cachedContentTokenCount": 40, "thoughtsTokenCount": 10, "totalTokenCount": 130}})
    module = report_module()
    entries = [{"jsonPayload": recorded[0]}, {"textPayload": json.dumps(recorded[0])}]
    summary = module.summarize(entries)
    assert summary["provider_calls"] == 1 and summary["distinct_accounts"] == 1
    assert summary["by_model"]["vertex/test-model"]["estimated_usd_known_calls"] is None
    assert str(uid) not in json.dumps(summary) and "by_account_hash" not in summary
    rates = {"vertex/test-model": {"currency": "USD", "input_per_million": 1,
        "cached_input_per_million": .1, "output_per_million": 2, "thinking_per_million": 2}}
    summary = module.summarize(entries, rates, per_account=True)
    model = summary["by_model"]["vertex/test-model"]
    assert model["estimated_usd_known_calls"] == pytest.approx(.000124)
    assert model["cost_estimate_complete"] is True
    assert str(uid) not in json.dumps(summary)
    # Missing thinking price must never understate a complete estimate.
    del rates["vertex/test-model"]["thinking_per_million"]
    assert module.estimated_cost(recorded[0], rates) is None
