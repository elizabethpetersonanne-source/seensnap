"""No live Cloud Run, Secret Manager or customer requests."""
import base64
import copy
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).parents[1]))
import revenuecat_candidate as c


TARGET = "seensnap-api-staging-billing-sandbox-k1-w2"
HEAD = "a" * 40
TOKEN = "private-test-token" * 3


def fixture():
    env = [{"name": "DATABASE_URL", "valueFrom": {"secretKeyRef": {"name": "db", "key": "latest"}}}]
    spec = {"containerConcurrency": 4, "serviceAccountName": c.RUNNER,
            "containers": [{"name": "generated-name", "env": env, "image": c.IMAGE}]}
    revisions = {}
    for name in (c.STABLE, c.SOURCE, TARGET):
        current = copy.deepcopy(spec)
        container = current["containers"][0]
        flags = {"SEENSNAP_RELEASE_COMMIT": c.COMMIT, **c.SAFETY}
        if name == c.STABLE:
            container["image"] = c.IMAGE.split("@")[0] + "@sha256:" + "a" * 64
            flags = {"SEENSNAP_RELEASE_COMMIT": "076568566f93c4f4d33e3332abbd951ac4f40fab"}
        if name == TARGET:
            flags.update(c.FLAGS)
            for key, secret, version in (("REVENUECAT_SECRET_API_KEY", c.API_KEY, "1"),
                                         ("REVENUECAT_WEBHOOK_TOKEN", c.TOKEN, "2")):
                container["env"].append({"name": key, "valueFrom": {"secretKeyRef": {
                    "name": secret, "key": version}}})
        container["env"].extend({"name": k, "value": v} for k, v in flags.items())
        revisions[name] = {"spec": current, "metadata": {"name": name, "labels": {
            "serving.knative.dev/service": c.r.SERVICE}}}
    return revisions


def service(revisions, name):
    spec = copy.deepcopy(revisions[name]["spec"])
    spec["containers"][0].pop("name")
    traffic = [{"revisionName": c.STABLE, "percent": 100}]
    for tag, revision in ((c.SOURCE_TAG, c.SOURCE), (c.TAG, TARGET)):
        if revision == c.SOURCE or name == TARGET:
            traffic.append({"tag": tag, "revisionName": revision, "url": f"https://{tag}---{c.HOST}"})
    return {"metadata": {"name": c.r.SERVICE, "resourceVersion": "1"},
            "spec": {"template": {"spec": spec}}, "status": {
                "url": "https://" + c.HOST, "latestReadyRevisionName": name,
                "latestCreatedRevisionName": name, "traffic": traffic}}


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.revisions = fixture()
        self.before = service(self.revisions, c.SOURCE)
        self.after = service(self.revisions, TARGET)
        self.enabled = True
        self.output = io.StringIO()
        self.enterContext(redirect_stdout(self.output))
        self.enterContext(patch.object(c.r, "command", side_effect=lambda *a: HEAD if a[1] == "rev-parse" else ""))
        self.enterContext(patch.object(c.r, "cloud", side_effect=self.cloud))
        self.describe = self.enterContext(patch.object(c.r, "describe_service",
            side_effect=[self.before, self.before, self.after, self.after]))
        self.deploy = self.enterContext(patch.object(c.r, "cloud_action"))
        self.enterContext(patch.object(c.r, "probe"))
        self.access = self.enterContext(patch.object(c.subprocess, "run",
            return_value=Mock(returncode=0, stdout=base64.urlsafe_b64encode(TOKEN.encode()))))
        self.https = self.enterContext(patch.object(c.http.client, "HTTPSConnection"))
        self.https.return_value.getresponse.side_effect = [
            self.response(200, {"commit": c.COMMIT, "revision": TARGET}),
            self.response(401), self.response(200, {"received": True})]

    @staticmethod
    def response(code, data=None):
        result = io.BytesIO(json.dumps(data).encode())
        result.status = code
        return result

    def cloud(self, project, *args):
        self.assertEqual(project, c.PROJECT)
        if args[0] == "projects":
            return {"projectId": project, "projectNumber": "451179869201"}
        if args[:2] == ("secrets", "describe"):
            return {"labels": {"provisioner": "seensnap-revenuecat-v1"}}
        if args[:3] == ("secrets", "versions", "describe"):
            name = args[4].removeprefix("--secret=")
            return {"name": f"projects/451179869201/secrets/{name}/versions/{args[3]}",
                    "state": "ENABLED" if self.enabled else "DISABLED"}
        self.assertEqual(args[:3], ("run", "revisions", "describe"))
        return self.revisions[args[3]]

    def apply(self):
        c.run("1", "2", True, HEAD)

    def test_dry_run_and_invalid_input_never_mutate_or_access_payloads(self):
        c.run("1", "2")
        for version in ("0", "latest", "1|BILLING_ENABLED=true"):
            with self.assertRaises(RuntimeError):
                c.run(version, "2", True, HEAD)
        self.enabled = False
        with self.assertRaises(RuntimeError):
            self.apply()
        self.deploy.assert_not_called()
        self.access.assert_not_called()

    def test_single_no_traffic_deployment_then_test_event_without_customer(self):
        self.apply()
        self.deploy.assert_called_once()
        args = self.deploy.call_args.args
        self.assertEqual(args[:4], (c.PROJECT, "run", "deploy", c.r.SERVICE))
        self.assertIn("--no-traffic", args)
        self.assertIn("--tag=billing-sandbox", args)
        self.assertIn("--image=" + c.IMAGE, args)
        self.assertIn("--update-secrets=REVENUECAT_SECRET_API_KEY=seensnap-revenuecat-api-key:1,"
                      "REVENUECAT_WEBHOOK_TOKEN=seensnap-revenuecat-webhook-token:2", args)
        flags = next(a for a in args if a.startswith("--update-env-vars="))
        self.assertTrue(flags.startswith("--update-env-vars=^|^"))
        self.assertIn("PREMIUM_PRODUCT_IDS=com.seensnap.premium.monthly,com.seensnap.premium.annual", flags)
        self.assertIn("BILLING_ENABLED=false", flags)
        self.assertIn("BETA_PREMIUM_AUTO_GRANT=false", flags)
        self.assertNotIn("BILLING_TEST_USER_IDS", flags)
        self.access.assert_called_once()
        self.assertIn("--secret=" + c.TOKEN, self.access.call_args.args[0])
        self.assertNotIn(TOKEN, str((args, self.access.call_args, self.output.getvalue())))
        _, unauth, auth = self.https.return_value.request.call_args_list
        self.assertNotIn("Authorization", unauth.args[3])
        self.assertEqual(auth.args[3]["Authorization"], "Bearer " + TOKEN)
        self.assertEqual(json.loads(auth.args[2])["event"], {
            "type": "TEST", "app_id": "app8109ca8e23", "id": "seensnap-config-check"})
        self.assertEqual(self.https.call_args.args[0], "billing-sandbox---seensnap-api-staging-7znwtd6zta-uc.a.run.app")

    def test_identical_rerun_verifies_without_deploying(self):
        self.describe.side_effect = [self.after, self.after]
        self.apply()
        self.deploy.assert_not_called()
        self.access.assert_called_once()

    def test_runtime_drift_and_untrusted_tags_stop_before_deploy(self):
        for case in ("image", "billing", "traffic", "tag", "concurrency", "race"):
            with self.subTest(case=case), self.assertRaises(RuntimeError):
                obj = copy.deepcopy(self.before)
                self.describe.side_effect = [obj, obj]
                spec = obj["spec"]["template"]["spec"]
                if case == "image":
                    spec["containers"][0]["image"] += "-other"
                if case == "billing":
                    spec["containers"][0]["env"].append({"name": "BILLING_ENABLED", "value": "true"})
                if case == "traffic":
                    obj["status"]["traffic"][0]["revisionName"] = TARGET
                if case == "tag":
                    obj["status"]["traffic"][1]["url"] = "https://other.run.app"
                if case == "concurrency":
                    spec["containerConcurrency"] = 80
                if case == "race":
                    obj["metadata"]["resourceVersion"] = "2"
                    self.describe.side_effect = [self.before, obj]
                self.apply()
        self.deploy.assert_not_called()
        self.access.assert_not_called()

    def test_wrong_secret_version_on_immutable_revision_stops_before_access(self):
        env = self.revisions[TARGET]["spec"]["containers"][0]["env"]
        next(e for e in env if e["name"] == "REVENUECAT_WEBHOOK_TOKEN")["valueFrom"]["secretKeyRef"]["key"] = "latest"
        with self.assertRaises(RuntimeError):
            self.apply()
        self.access.assert_not_called()

    def test_no_token_on_unexpected_revision_or_unauthenticated_success_or_redirect(self):
        for revision, code in ((c.SOURCE, 401), (TARGET, 200), (TARGET, 302)):
            with self.subTest(revision=revision, status=code), self.assertRaises(RuntimeError):
                self.https.return_value.getresponse.side_effect = [
                    self.response(200, {"commit": c.COMMIT, "revision": revision}), self.response(code)]
                c.probe(TARGET, "2")
        self.access.assert_not_called()


if __name__ == "__main__":
    unittest.main()
