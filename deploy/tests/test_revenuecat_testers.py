"""Sandbox deployment guard tests; no live credentials, builds or traffic."""
import copy
import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import call, patch

sys.path.insert(0, str(Path(__file__).parent))
import test_revenuecat_candidate as base
import revenuecat_testers as t

UID = "00000000-0000-4000-8000-000000000001"
TARGET = f"{t.r.SERVICE}-{t.c.TAG}-{base.HEAD[:12]}"
IMAGE = t.REPO + "@sha256:" + "b" * 64


class TesterRollout(unittest.TestCase):
    def setUp(self):
        self.enabled = True
        self.revisions = base.fixture()
        original = self.revisions.pop(base.TARGET)
        original["metadata"]["name"] = t.BASE
        self.revisions[t.BASE] = original
        for item in original["spec"]["containers"][0]["env"]:
            if item["name"] == "REVENUECAT_WEBHOOK_TOKEN":
                item["valueFrom"]["secretKeyRef"]["key"] = "1"
        updated = copy.deepcopy(original)
        updated["metadata"]["name"] = TARGET
        self.revisions[TARGET] = updated
        container = updated["spec"]["containers"][0]
        container["image"] = IMAGE
        for item in container["env"]:
            if item["name"] == "SEENSNAP_RELEASE_COMMIT":
                item["value"] = base.HEAD
        container["env"].extend([{"name": "BILLING_SANDBOX_SALES_ENABLED", "value": "true"},
                                  {"name": "BILLING_TEST_USER_IDS", "value": UID}])
        with patch.object(base, "TARGET", t.BASE):
            self.before = base.service(self.revisions, t.BASE)
        with patch.object(base, "TARGET", TARGET):
            self.after = base.service(self.revisions, TARGET)
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.paths = set(t.RUNTIME_FILES)
        self.enterContext(patch.object(t.r, "command", side_effect=lambda *a: {
            "rev-parse": base.HEAD, "diff": "\n".join(self.paths)}.get(a[1], "")))
        self.enterContext(patch.object(t.r, "cloud", side_effect=lambda *a: base.CandidateTests.cloud(self, *a)))
        self.current = copy.deepcopy(self.before)
        self.enterContext(patch.object(t.r, "describe_service",
            side_effect=[self.before, self.current, self.after, self.after]))
        self.enterContext(patch.object(t.sys.stdin, "isatty", return_value=True))
        self.prompt = self.enterContext(patch.object(t.getpass, "getpass", return_value=UID))
        self.build = self.enterContext(patch.object(t, "build", return_value=IMAGE))
        self.deploy = self.enterContext(patch.object(t.r, "cloud_action"))
        self.probe = self.enterContext(patch.object(t.c, "probe"))

    def test_read_only_checks_pins_without_credentials(self):
        t.run(base.HEAD)
        self.prompt.assert_not_called()
        self.build.assert_not_called()
        self.probe.assert_not_called()
        self.deploy.assert_not_called()

    def test_no_changes_on_schema_drift_or_wrong_pin(self):
        self.paths.add("apps/api/alembic/versions/other.py")
        with self.assertRaises(RuntimeError):
            t.run(base.HEAD, True)
        self.paths = set(t.RUNTIME_FILES)
        for item in self.before["spec"]["template"]["spec"]["containers"][0]["env"]:
            if item["name"] == "REVENUECAT_WEBHOOK_TOKEN":
                item["valueFrom"]["secretKeyRef"]["key"] = "latest"
        with self.assertRaises(RuntimeError):
            t.run(base.HEAD, True)
        self.build.assert_not_called()
        self.deploy.assert_not_called()

    def test_reject_invalid_duplicate_or_excessive_ids(self):
        for entry in ("", UID + "|BILLING_ENABLED=true", UID + "," + UID, ",".join(
                UID[:-1] + str(x) for x in range(1, 7))):
            self.prompt.return_value = entry
            with self.assertRaises(RuntimeError):
                t.testers()

    def test_changed_service_aborts_before_deploy(self):
        self.current["metadata"]["resourceVersion"] = "2"
        with self.assertRaises(RuntimeError):
            t.run(base.HEAD, True)
        self.deploy.assert_not_called()

    def test_member_profile_only_accepts_one_seen_snap_share(self):
        url = "https://seensnapalpha.netlify.app/profile/" + UID
        self.prompt.return_value = url
        self.assertEqual(t.testers(True), [UID])
        for value in (UID, url + "?other=" + UID, url + "," + url, url.replace("profile", "lists"),
                      url.replace(".app/", ".app.example/"), url + "|BILLING_ENABLED=true",
                      url.replace(UID, "00000000-0000-0000-0000-000000000000")):
            self.prompt.return_value = value
            with self.assertRaises(RuntimeError):
                t.testers(True)

    def test_member_mode_is_temporary_and_does_not_write_a_permanent_tester_id(self):
        self.prompt.return_value = "Test, Person on SeenSnap — https://seensnapalpha.netlify.app/profile/" + UID
        for target in (self.after["spec"]["template"]["spec"], self.revisions[TARGET]["spec"]):
            env = target["containers"][0]["env"]
            env[:] = [e for e in env if e["name"] != "BILLING_TEST_USER_IDS"]
            env.extend([{"name": "BILLING_SANDBOX_MEMBER_ID", "value": UID},
                        {"name": "BILLING_SANDBOX_MEMBER_UNTIL", "value": "1800086400"}])
        with patch.object(t, "time", return_value=1800000000):
            t.run(base.HEAD, True, member_profile=True)
        args = self.deploy.call_args.args
        self.assertIn("--no-traffic", args)
        self.assertIn("--tag=billing-sandbox", args)
        self.assertNotIn("BILLING_TEST_USER_IDS", " ".join(args))
        self.assertIn("BILLING_ENABLED=false", " ".join(args))
        self.assertIn("member_test_ends_utc", self.output.getvalue())
        self.assertNotIn(UID, self.output.getvalue())
        self.assertNotIn("Test, Person", " ".join(args))

    def test_restricted_probe_and_deploy(self):
        t.run(base.HEAD, True)
        self.deploy.assert_called_once()
        args = self.deploy.call_args.args
        self.assertIn("--no-traffic", args)
        self.assertIn("--tag=billing-sandbox", args)
        self.assertIn("--image=" + IMAGE, args)
        self.assertIn("BILLING_TEST_USER_IDS=" + UID + "|BILLING_ENABLED=false", " ".join(args))
        self.assertEqual(self.probe.call_args_list, [call(t.BASE, "1"), call(TARGET, "1", commit=base.HEAD)])
        self.assertNotIn(UID, self.output.getvalue())

    def test_changed_traffic_never_reports_success(self):
        self.after["status"]["traffic"][0]["revisionName"] = TARGET
        with self.assertRaises(RuntimeError):
            t.run(base.HEAD, True)
        self.assertNotIn('"synthetic_webhook": "passed"', self.output.getvalue())
