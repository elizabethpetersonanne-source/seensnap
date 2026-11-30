import importlib.util
import json
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).parents[1]))
from launch_status import summary


class LaunchStatusTests(unittest.TestCase):
    def test_only_allowlisted_config_and_aggregate_requests_are_printed(self):
        service = {"spec": {"template": {"spec": {"containerConcurrency": 4, "containers": [{"env": [
            {"name": "CONCIERGE_AI_MODEL", "value": "configured-model"},
            {"name": "REVENUECAT_SECRET_API_KEY", "value": "must-not-appear"},
            {"name": "DATABASE_URL", "value": "must-not-appear-either"},
        ]}]}}}, "status": {"traffic": [{"revisionName": "serving", "percent": 100}]}}
        logs = [{"httpRequest": {"requestUrl": "https://api.invalid/api/v1/me/picks/collections?secret=hidden",
                                  "latency": "2s", "status": 200}, "textPayload": "private prompt"}]
        result = summary(service, logs)
        self.assertEqual(result["configuration"]["CONCIERGE_AI_MODEL"], "configured-model")
        self.assertEqual(result["recent_request_timings"]["My Picks"]["p95_seconds"], 2)
        rendered = json.dumps(result)
        for forbidden in ("must-not-appear", "private prompt", "secret=hidden", "DATABASE_URL"):
            self.assertNotIn(forbidden, rendered)
