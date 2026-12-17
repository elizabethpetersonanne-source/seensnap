"""Regression checks for rollout failure boundaries; no cloud credentials used."""
import copy
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("rollout", Path(__file__).parents[1] / "rollout_existing.py")
rollout = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rollout)
PROJECT = "verified-project"
IMAGE = f"us-central1-docker.pkg.dev/{PROJECT}/seensnap/api"
COMMIT = "a" * 40
SOURCE_COMMIT = "c" * 40
BUILD_ID = "cda1b727-58d4-4b8b-9c76-4f6590930471"
SQL = f"{PROJECT}:us-central1:beta-db"
IOS_CLIENT = "123456-testios.apps.googleusercontent.com"
ENV = [
    {"name": "DATABASE_URL", "valueFrom": {"secretKeyRef": {"name": "db", "key": "latest"}}},
    {"name": "TMDB_API_KEY", "valueFrom": {"secretKeyRef": {"name": "tmdb", "key": "latest"}}},
    {"name": "CONCIERGE_AI_PROVIDER", "value": "vertex"},
    {"name": "GCP_PROJECT_ID", "value": PROJECT},
    {"name": "REVENUECAT_SECRET_API_KEY", "valueFrom": {"secretKeyRef": {"name": "revenuecat", "key": "7"}}},
    {"name": "REVENUECAT_WEBHOOK_TOKEN", "valueFrom": {"secretKeyRef": {"name": "webhook", "key": "3"}}},
    {"name": "BILLING_ENABLED", "value": "false"},
]


def fixtures():
    template = {
        "metadata": {"annotations": {"run.googleapis.com/cloudsql-instances": SQL}},
        "spec": {"containerConcurrency": 4, "serviceAccountName": "api-runner@example.invalid",
                 "timeoutSeconds": 90,
                 "containers": [{"image": IMAGE + ":old", "env": copy.deepcopy(ENV),
                                 "resources": {"limits": {"cpu": "1", "memory": "512Mi"}}}]},
    }
    service = {"spec": {"template": template}, "status": {
        "url": "https://beta.run.app", "traffic": [{"revisionName": "old-revision", "percent": 100}],
    }}
    # Cloud Run v1 Job: execution metadata is separate from the task
    # template. Match the documented API shape, not the Service shape.
    job_template = {"spec": copy.deepcopy(template["spec"])}
    job_template["spec"]["containers"][0].update(command=["alembic"], args=["upgrade", "head"])
    job = {"spec": {"template": {
        "metadata": copy.deepcopy(template["metadata"]),
        "spec": {"taskCount": 1, "parallelism": 1, "template": job_template},
    }}}
    return service, job


class RolloutSafetyTests(unittest.TestCase):
    def test_probe_requires_real_database_read_even_when_health_is_ok(self):
        import io
        from urllib.error import HTTPError
        def response(value):
            return io.BytesIO(json.dumps(value).encode())
        schema = {"paths": {path: {method: {}} for path, method in rollout.REQUIRED_ROUTES.items()}}
        for status, detail, succeeds in ((404, "Title not found", True), (500, "DB unavailable", False),
                                        (404, "Proxy not found", False)):
            with self.subTest(status=status, detail=detail), patch.object(rollout.urllib.request, "urlopen",
                side_effect=[response({"status": "ok"}), response(schema),
                    HTTPError("https://candidate.run.app", status, "error", {}, response({"detail": detail}))]):
                if succeeds:
                    rollout.probe("https://candidate.run.app")
                else:
                    with self.assertRaisesRegex(RuntimeError, "database read"):
                        rollout.probe("https://candidate.run.app")

    def test_retired_model_requires_explicit_candidate_override(self):
        service, job = fixtures()
        env = service["spec"]["template"]["spec"]["containers"][0]["env"]
        env.extend([{"name": "CONCIERGE_AI_MODEL", "value": "gemini-2.5-flash"},
                    {"name": "CONCIERGE_AI_LOCATION", "value": "us-central1"}])
        original = copy.deepcopy(service)
        with self.assertRaisesRegex(RuntimeError, "retired"):
            rollout.validate(service, job, PROJECT)
        overrides = {"CONCIERGE_AI_MODEL": "gemini-3.5-flash-lite", "CONCIERGE_AI_LOCATION": "us"}
        self.assertEqual(rollout.validate(service, job, PROJECT, concierge_override=overrides), (IMAGE, "beta-db"))
        self.assertEqual(service, original, "Preflight must not mutate the running service")
        overrides["CONCIERGE_AI_LOCATION"] = "us-central1"
        with self.assertRaisesRegex(RuntimeError, "endpoint"):
            rollout.validate(service, job, PROJECT, concierge_override=overrides)

    def test_resource_reader_keeps_valid_json_and_rejects_noisy_output_safely(self):
        build = {"status": "SUCCESS", "id": "test-build"}
        with patch.object(rollout, "command", return_value=json.dumps(build)):
            self.assertEqual(rollout.cloud(PROJECT, "builds", "submit", "archive.tar.gz"), build)
        for raw in ("", "Build log: sensitive-value\n" + json.dumps(build), "null", "[]"):
            with self.subTest(raw=raw), patch.object(rollout, "command", return_value=raw):
                with self.assertRaises(RuntimeError) as raised:
                    rollout.cloud(PROJECT, "builds", "submit", "archive.tar.gz")
                self.assertIn("gcloud builds submit", str(raised.exception))
                self.assertNotIn("sensitive-value", str(raised.exception))

    def test_mutations_accept_empty_success_but_reject_failed_commands(self):
        with patch.object(rollout.subprocess, "Popen") as popen:
            process = popen.return_value.__enter__.return_value
            process.returncode = 0
            process.communicate.return_value = ("", "")
            rollout.cloud_action(PROJECT, "sql", "backups", "create")
            process.returncode = 1
            process.communicate.return_value = ("sensitive-value", "sensitive-value")
            with self.assertRaises(RuntimeError) as raised:
                rollout.cloud_action(PROJECT, "sql", "backups", "create")
            self.assertNotIn("sensitive-value", str(raised.exception))

    def test_slow_command_shows_heartbeat_without_logging_captured_output(self):
        with patch.object(rollout.subprocess, "Popen") as popen, \
             patch.object(rollout.time, "monotonic", side_effect=[100, 120]), \
             patch("builtins.print") as printer:
            process = popen.return_value.__enter__.return_value
            process.returncode = 0
            process.communicate.side_effect = [
                subprocess.TimeoutExpired("gcloud", 20, output="sensitive-value"),
                ('{"status":"SUCCESS"}', "sensitive-value"),
            ]
            self.assertEqual(rollout.command("gcloud", "builds", "describe", BUILD_ID), '{"status":"SUCCESS"}')
            self.assertIn("Waiting for gcloud builds describe (20s elapsed)", printer.call_args.args[0])
            self.assertNotIn("sensitive-value", printer.call_args.args[0])

    def test_command_drains_real_child_stdout_and_stderr(self):
        # Exercise actual pipe handling, not only mocked resource responses.
        result = rollout.command(sys.executable, "-c", "import sys; sys.stderr.write('sensitive-value'); print('ok')")
        self.assertEqual(result, "ok")
        with self.assertRaises(RuntimeError) as raised:
            rollout.command(sys.executable, "-c", "import sys; sys.stderr.write('sensitive-value'); sys.exit(7)")
        self.assertNotIn("sensitive-value", str(raised.exception))

    def previous_build(self):
        tag = f"{IMAGE}:beta-{SOURCE_COMMIT[:10]}-123"
        return {"id": BUILD_ID, "projectId": PROJECT, "status": "SUCCESS", "images": [tag],
                "results": {"images": [{"name": tag, "digest": "sha256:" + "b" * 64}]}}

    def test_reuse_checks_source_ancestry_api_tree_build_project_tag_and_digest(self):
        with patch.object(rollout, "command", side_effect=["", "same-api-tree", "same-api-tree"]) as git, \
             patch.object(rollout, "cloud", return_value=self.previous_build()) as cloud, patch("builtins.print"):
            reuse = rollout.reusable_build(PROJECT, COMMIT, IMAGE, BUILD_ID, SOURCE_COMMIT)
        self.assertEqual(git.call_args_list[0].args, ("git", "merge-base", "--is-ancestor", SOURCE_COMMIT, COMMIT))
        self.assertEqual(cloud.call_args.args, (PROJECT, "builds", "describe", BUILD_ID))
        self.assertEqual(reuse, {"id": BUILD_ID, "commit": SOURCE_COMMIT, "api_tree": "same-api-tree",
                                "image": IMAGE + "@sha256:" + "b" * 64})

    def test_reuse_rejects_different_backend_or_unrelated_source_before_cloud_call(self):
        for responses in (["", "older-api", "reviewed-api"], [RuntimeError("not an ancestor")]):
            with self.subTest(responses=responses), patch.object(rollout, "command", side_effect=responses), \
                 patch.object(rollout, "cloud") as cloud:
                with self.assertRaises(RuntimeError):
                    rollout.reusable_build(PROJECT, COMMIT, IMAGE, BUILD_ID, SOURCE_COMMIT)
                cloud.assert_not_called()

    def test_reuse_rejects_invalid_or_unrelated_build_receipts(self):
        for change in ("id", "project", "cancelled", "running", "wrong-tag", "wrong-repo", "extra-image", "digest", "duplicate-result"):
            with self.subTest(change=change):
                build = self.previous_build()
                if change == "id":
                    build["id"] = "different-build"
                elif change == "project":
                    build["projectId"] = "other-project"
                elif change in {"cancelled", "running"}:
                    build["status"] = "CANCELLED" if change == "cancelled" else "WORKING"
                elif change == "wrong-tag":
                    build["images"] = [IMAGE + ":main"]
                elif change == "wrong-repo":
                    build["images"] = [build["images"][0].replace(IMAGE, IMAGE + "-other")]
                elif change == "extra-image":
                    build["images"].append(IMAGE + ":unreviewed")
                elif change == "digest":
                    build["results"]["images"][0]["digest"] = "not-a-digest"
                else:
                    build["results"]["images"].append(dict(build["results"]["images"][0]))
                with patch.object(rollout, "command", side_effect=["", "same", "same"]), \
                     patch.object(rollout, "cloud", return_value=build), patch("builtins.print"):
                    with self.assertRaises(RuntimeError):
                        rollout.reusable_build(PROJECT, COMMIT, IMAGE, BUILD_ID, SOURCE_COMMIT)

    def test_preflight_accepts_documented_job_execution_attachment(self):
        service, job = fixtures()
        self.assertNotIn("metadata", job["spec"]["template"]["spec"]["template"])
        self.assertEqual(rollout.validate(service, job, PROJECT), (IMAGE, "beta-db"))

    def test_preflight_does_not_accept_attachment_at_wrong_task_level(self):
        service, job = fixtures()
        execution = job["spec"]["template"]
        execution["spec"]["template"]["metadata"] = execution.pop("metadata")
        with self.assertRaisesRegex(RuntimeError, "same single Cloud SQL attachment"):
            rollout.validate(service, job, PROJECT)

    def test_preflight_rejects_missing_or_multiple_actual_attachments(self):
        key = "run.googleapis.com/cloudsql-instances"
        for connection in ("", SQL + "," + PROJECT + ":us-central1:other-db"):
            with self.subTest(connection=connection):
                service, job = fixtures()
                service["spec"]["template"]["metadata"]["annotations"][key] = connection
                job["spec"]["template"]["metadata"]["annotations"][key] = connection
                with self.assertRaisesRegex(RuntimeError, "same single Cloud SQL attachment"):
                    rollout.validate(service, job, PROJECT)

    def test_preflight_rejects_wrong_database_job_or_disabled_concierge(self):
        for change in ("database", "command", "provider", "sql", "parallelism"):
            with self.subTest(change=change):
                service, job = fixtures()
                task = job["spec"]["template"]["spec"]
                worker = task["template"]["spec"]["containers"][0]
                if change == "database":
                    worker["env"][0]["valueFrom"]["secretKeyRef"]["name"] = "different-db"
                elif change == "command":
                    worker["args"] = ["downgrade", "base"]
                elif change == "provider":
                    service["spec"]["template"]["spec"]["containers"][0]["env"][2]["value"] = ""
                elif change == "sql":
                    job["spec"]["template"]["metadata"]["annotations"]["run.googleapis.com/cloudsql-instances"] = "other:region:db"
                else:
                    task["parallelism"] = 2
                with self.assertRaises(RuntimeError):
                    rollout.validate(service, job, PROJECT)

    def execute(self, failure=None, reuse=False, google_ios_client_id=None, web_client=None,
                candidate_only=False, safety_override=None, compatible_clients_ready=False):
        service, job = fixtures()
        if web_client:
            service["spec"]["template"]["spec"]["containers"][0]["env"].append(copy.deepcopy(web_client))
        suffix = "beta-aaaaaaaaaa-123"
        revision = f"{rollout.SERVICE}-{suffix}"
        candidate = copy.deepcopy(service)
        candidate_env = candidate["spec"]["template"]["spec"]["containers"][0]["env"]
        candidate_env.append({"name": "SEENSNAP_RELEASE_COMMIT", "value": SOURCE_COMMIT if reuse else COMMIT})
        candidate_env.extend({"name": key, "value": value} for key, value in (safety_override or {}).items())
        if google_ios_client_id and failure != "google-missing":
            candidate_env.append({"name": "GOOGLE_OAUTH_IOS_CLIENT_ID", "value":
                                  "wrong-client" if failure == "google-config" else google_ios_client_id})
        if failure == "web-config":
            candidate_env[:] = [entry for entry in candidate_env if entry["name"] != "GOOGLE_OAUTH_CLIENT_ID"]
        if failure == "billing-config":
            next(e for e in candidate_env if e["name"] == "BILLING_ENABLED")["value"] = "true"
        if failure == "secret-config":
            next(e for e in candidate_env if e["name"] == "REVENUECAT_SECRET_API_KEY")["valueFrom"]["secretKeyRef"]["key"] = "latest"
        if failure == "concurrency":
            candidate["spec"]["template"]["spec"]["containerConcurrency"] = 80
        if failure == "service-account":
            candidate["spec"]["template"]["spec"]["serviceAccountName"] = "another@example.invalid"
        if failure == "cloudsql":
            candidate["spec"]["template"]["metadata"]["annotations"]["run.googleapis.com/cloudsql-instances"] = "another-project:region:database"
        if failure == "photo-config":
            next(e for e in candidate_env if e["name"] == "MODERATION_IMAGE_PROJECT")["value"] = "unreviewed-project"
        candidate["spec"]["template"]["spec"]["containers"][0]["image"] = IMAGE + "@sha256:" + "b" * 64
        candidate["status"].update(latestReadyRevisionName=revision)
        candidate["status"]["traffic"].append({"tag": suffix, "revisionName": revision, "url": "https://candidate.run.app"})
        live = copy.deepcopy(candidate)
        live["status"]["traffic"] = [{"revisionName": revision, "percent": 100}]
        calls = []

        def cloud(project, *args):
            calls.append(args)
            if args[:2] == ("builds", "submit"):
                self.assertIn("--suppress-logs", args)
                if failure == "build-output":
                    raise RuntimeError("Could not read structured output from gcloud builds submit.")
                return {"status": "FAILURE" if failure == "build" else "SUCCESS", "results": {"images": [{
                    "name": IMAGE + ":" + suffix,
                    "digest": "" if failure == "digest" else "sha256:" + "b" * 64,
                }]}}
            if failure == "backup" and args[:3] == ("sql", "backups", "create"):
                raise RuntimeError("backup failed")
            if failure == "migration" and args[:3] == ("run", "jobs", "execute"):
                raise RuntimeError("migration failed")
            return {}

        def probe(url):
            calls.append(("probe", url))
            if failure == "probe":
                raise RuntimeError("candidate probe failed")

        reuse_receipt = {"id": BUILD_ID, "commit": SOURCE_COMMIT,
                         "image": IMAGE + "@sha256:" + "b" * 64} if reuse else None
        with patch.object(rollout, "cloud", side_effect=cloud), \
             patch.object(rollout, "cloud_action", side_effect=cloud), \
             patch.object(rollout, "describe_service", side_effect=[service, service, candidate, candidate, live]), \
             patch.object(rollout, "describe_job", return_value=job), \
             patch.object(rollout, "probe", side_effect=probe), \
             patch.object(rollout.time, "time", return_value=123), \
             patch.object(rollout.subprocess, "run") as archive, patch("builtins.print"):
            if failure:
                with self.assertRaises(RuntimeError):
                    rollout.rollout(PROJECT, service, job, COMMIT, IMAGE, "beta-db", reuse=reuse_receipt,
                                    google_ios_client_id=google_ios_client_id, safety_override=safety_override,
                                    candidate_only=candidate_only, compatible_clients_ready=compatible_clients_ready)
            else:
                rollout.rollout(PROJECT, service, job, COMMIT, IMAGE, "beta-db", reuse=reuse_receipt,
                                google_ios_client_id=google_ios_client_id, safety_override=safety_override,
                                candidate_only=candidate_only, compatible_clients_ready=compatible_clients_ready)
            if reuse:
                archive.assert_not_called()
        return calls

    def test_invalid_ios_client_stops_before_any_cloud_operation(self):
        for client in ("", "web-client", IOS_CLIENT + ",OTHER=value", IOS_CLIENT + "\n", "--clear-env-vars"):
            with self.subTest(client=client), patch.object(rollout, "cloud") as cloud, \
                 patch.object(rollout, "cloud_action") as action, patch.object(rollout, "command") as command, \
                 patch.object(sys, "argv", ["rollout", "--google-ios-client-id=" + client]):
                with self.assertRaisesRegex(RuntimeError, "public iOS Google OAuth client ID"):
                    rollout.main()
                cloud.assert_not_called()
                action.assert_not_called()
                command.assert_not_called()

    def test_ios_client_update_retains_web_client_and_candidate_gates(self):
        for web_client in (None, {"name": "GOOGLE_OAUTH_CLIENT_ID", "value": "existing-web-client"},
                           {"name": "GOOGLE_OAUTH_CLIENT_ID", "valueFrom": {
                               "secretKeyRef": {"name": "web-client", "key": "latest"}}}):
            with self.subTest(web_client=web_client):
                calls = self.execute(google_ios_client_id=IOS_CLIENT, web_client=web_client)
                deployment = next(i for i, a in enumerate(calls) if a[:2] == ("run", "deploy"))
                self.assertIn("--no-traffic", calls[deployment])
                self.assertIn(f"--update-env-vars=GOOGLE_OAUTH_IOS_CLIENT_ID={IOS_CLIENT},SEENSNAP_RELEASE_COMMIT={COMMIT}", calls[deployment])
                probe = next(i for i, a in enumerate(calls) if a[0] == "probe")
                promote = next(i for i, a in enumerate(calls) if a[:3] == ("run", "services", "update-traffic"))
                self.assertTrue(deployment < probe < promote)
                self.assertFalse(any(a.startswith(("--set-env", "--clear-env", "--set-secrets", "--clear-secrets"))
                                     for call in calls for a in call))

    def test_ios_or_web_configuration_mismatch_blocks_traffic_promotion(self):
        for failure in ("google-missing", "google-config", "web-config"):
            with self.subTest(failure=failure):
                calls = self.execute(failure=failure, google_ios_client_id=IOS_CLIENT,
                                     web_client={"name": "GOOGLE_OAUTH_CLIENT_ID", "value": "existing-web-client"})
                self.assertFalse(any(a[:3] == ("run", "services", "update-traffic") for a in calls))

    def test_reuse_skips_build_but_retains_backup_migration_and_candidate_gates(self):
        calls = self.execute(reuse=True)
        self.assertFalse(any(a[:2] == ("builds", "submit") for a in calls))
        backup = next(i for i, a in enumerate(calls) if a[:3] == ("sql", "backups", "create"))
        migration = next(i for i, a in enumerate(calls) if a[:3] == ("run", "jobs", "execute"))
        deployment = next(i for i, a in enumerate(calls) if a[:2] == ("run", "deploy"))
        probe = next(i for i, a in enumerate(calls) if a[0] == "probe")
        promote = next(i for i, a in enumerate(calls) if a[:3] == ("run", "services", "update-traffic"))
        self.assertTrue(backup < migration < deployment < probe < promote)
        for failure in ("backup", "migration", "probe"):
            with self.subTest(failure=failure):
                failed = self.execute(failure=failure, reuse=True)
                self.assertFalse(any(a[:3] == ("run", "services", "update-traffic") for a in failed))

    def test_build_failure_bad_output_or_missing_digest_prevents_database_changes(self):
        for failure in ("build", "build-output", "digest"):
            with self.subTest(failure=failure):
                calls = self.execute(failure)
                self.assertFalse(any(a[0] in {"run", "sql"} for a in calls))

    def test_success_backs_up_then_migrates_then_checks_before_traffic(self):
        calls = self.execute()
        operations = [args[:3] for args in calls]
        backup = operations.index(("sql", "backups", "create"))
        migration = operations.index(("run", "jobs", "execute"))
        deployment = next(i for i, a in enumerate(calls) if a[:2] == ("run", "deploy"))
        probe = next(i for i, a in enumerate(calls) if a[0] == "probe")
        promote = operations.index(("run", "services", "update-traffic"))
        self.assertTrue(backup < migration < deployment < probe < promote)
        self.assertIn("--no-traffic", calls[deployment])
        for args in calls:
            self.assertFalse(any(a.startswith(("--set-env", "--clear-env", "--set-secrets", "--clear-secrets", "--allow-unauthenticated")) for a in args))
        self.assertIn("--wait", calls[migration])
        self.assertIn(f"--to-revisions={rollout.SERVICE}-beta-aaaaaaaaaa-123=100", calls[promote])

    def test_backup_failure_prevents_migration_and_deployment(self):
        calls = self.execute("backup")
        self.assertFalse(any(a[0] == "run" for a in calls))

    def test_migration_failure_prevents_service_deployment(self):
        calls = self.execute("migration")
        self.assertFalse(any(a[:2] == ("run", "deploy") for a in calls))

    def test_candidate_failure_prevents_traffic_promotion(self):
        calls = self.execute("probe")
        self.assertFalse(any(a[:3] == ("run", "services", "update-traffic") for a in calls))

    def test_candidate_only_migrates_and_probes_but_does_not_promote(self):
        overrides = rollout.safety_config("true", "vision", PROJECT)
        calls = self.execute(candidate_only=True, safety_override=overrides)
        self.assertTrue(any(a[:3] == ("sql", "backups", "create") for a in calls))
        self.assertTrue(any(a[:3] == ("run", "jobs", "execute") for a in calls))
        self.assertEqual([a for a in calls if a[0] == "probe"], [("probe", "https://candidate.run.app")])
        self.assertFalse(any(a[:3] == ("run", "services", "update-traffic") for a in calls))
        deploy = next(a for a in calls if a[:2] == ("run", "deploy"))
        self.assertIn("--no-traffic", deploy)
        self.assertIn("--tag=beta-aaaaaaaaaa-123", deploy)
        env = next(a for a in deploy if a.startswith("--update-env-vars="))
        self.assertIn("AGE_ELIGIBILITY_ENFORCED=true", env)
        self.assertIn("MODERATION_IMAGE_PROJECT=" + PROJECT, env)
        self.assertNotIn("REVENUECAT", env)
        self.assertNotIn("BILLING", env)

    def test_strict_age_promotion_requires_available_compatible_clients_before_mutation(self):
        calls = self.execute("client-not-ready", safety_override={"AGE_ELIGIBILITY_ENFORCED": "true"})
        self.assertEqual(calls, [])
        calls = self.execute(safety_override={"AGE_ELIGIBILITY_ENFORCED": "true"}, compatible_clients_ready=True)
        self.assertTrue(any(a[:3] == ("run", "services", "update-traffic") for a in calls))

    def test_candidate_must_preserve_secrets_billing_concurrency_identity_and_database(self):
        for change in ("billing-config", "secret-config", "concurrency", "service-account", "cloudsql"):
            with self.subTest(change=change):
                calls = self.execute(change)
                self.assertFalse(any(a[:3] == ("run", "services", "update-traffic") for a in calls))

    def test_requested_photo_configuration_must_match_candidate(self):
        calls = self.execute("photo-config", safety_override=rollout.safety_config(None, "vision", PROJECT))
        self.assertFalse(any(a[:3] == ("run", "services", "update-traffic") for a in calls))

    def test_only_explicit_nonbilling_safety_configuration_is_accepted(self):
        for values in (("maybe", None, None), (None, "vision", None),
                       (None, "other", PROJECT), (None, "vision", PROJECT + ",BILLING_ENABLED=true")):
            with self.subTest(values=values), self.assertRaises(RuntimeError):
                rollout.safety_config(*values)
        self.assertEqual(rollout.safety_config(), {})

    def test_candidate_only_without_apply_cannot_be_misread_as_a_deployment(self):
        with patch.object(sys, "argv", ["rollout", "--candidate-only"]), patch.object(rollout, "command") as command:
            with self.assertRaisesRegex(RuntimeError, "requires --apply"):
                rollout.main()
            command.assert_not_called()

    def test_photo_preflight_reads_enabled_api_without_enabling_or_changing_iam(self):
        overrides = rollout.safety_config(None, "vision", PROJECT)
        with patch.object(rollout, "command", return_value="vision.googleapis.com") as command:
            rollout.verify_photo_api_enabled(PROJECT, overrides)
            self.assertEqual(command.call_args.args[:4], ("gcloud", "services", "list", "--enabled"))
            self.assertNotIn("enable", command.call_args.args)
            self.assertNotIn("add-iam-policy-binding", command.call_args.args)
        with patch.object(rollout, "command", return_value=""), self.assertRaisesRegex(RuntimeError, "not enabled"):
            rollout.verify_photo_api_enabled(PROJECT, overrides)
        with patch.object(rollout, "command") as command:
            rollout.verify_photo_api_enabled(PROJECT, {})
            command.assert_not_called()

    def test_serving_baseline_rejects_unacknowledged_pending_candidate_settings(self):
        for change in ("secret", "billing", "age", "identity", "concurrency", "sql", "repo"):
            with self.subTest(change=change):
                service, _ = fixtures()
                revision = {"metadata": {"name": "old-revision",
                    "annotations": copy.deepcopy(service["spec"]["template"]["metadata"]["annotations"])},
                    "spec": copy.deepcopy(service["spec"]["template"]["spec"])}
                spec = service["spec"]["template"]["spec"]
                env = spec["containers"][0]["env"]
                if change == "secret":
                    env[0]["valueFrom"]["secretKeyRef"]["name"] = "another-db"
                elif change == "billing":
                    next(e for e in env if e["name"] == "BILLING_ENABLED")["value"] = "true"
                elif change == "age":
                    env.append({"name": "AGE_ELIGIBILITY_ENFORCED", "value": "true"})
                elif change == "identity":
                    spec["serviceAccountName"] = "unreviewed@example.invalid"
                elif change == "concurrency":
                    spec["containerConcurrency"] = 80
                elif change == "sql":
                    service["spec"]["template"]["metadata"]["annotations"]["run.googleapis.com/cloudsql-instances"] = "another:region:db"
                else:
                    spec["containers"][0]["image"] = IMAGE + "-other:pending"
                with patch.object(rollout, "cloud", return_value=revision), self.assertRaises(RuntimeError):
                    rollout.verify_serving_baseline(PROJECT, service, set())

    def test_serving_baseline_accepts_generated_single_container_name_without_mutation(self):
        service, _ = fixtures()
        revision = {"metadata": {"name": "old-revision",
            "labels": {"serving.knative.dev/service": rollout.SERVICE},
            "annotations": copy.deepcopy(service["spec"]["template"]["metadata"]["annotations"])},
            "spec": copy.deepcopy(service["spec"]["template"]["spec"])}
        revision["spec"]["containers"][0]["name"] = "api-1"
        original_service, original_revision = copy.deepcopy(service), copy.deepcopy(revision)
        with patch.object(rollout, "cloud", return_value=revision) as cloud:
            rollout.verify_serving_baseline(PROJECT, service, set())
        cloud.assert_called_once_with(PROJECT, "run", "revisions", "describe", "old-revision", "--region=" + rollout.REGION)
        self.assertEqual(service, original_service)
        self.assertEqual(revision, original_revision)

    def test_single_container_name_omission_is_symmetric_and_preserves_inputs(self):
        for old_name, new_name in ((None, "api-1"), ("api-1", None), ("api-1", "api-1")):
            with self.subTest(old_name=old_name, new_name=new_name):
                before, _ = fixtures()
                candidate = copy.deepcopy(before)
                for resource, name in ((before, old_name), (candidate, new_name)):
                    if name is not None:
                        resource["spec"]["template"]["spec"]["containers"][0]["name"] = name
                originals = copy.deepcopy((before, candidate))
                rollout.verify_preserved_configuration(before, candidate, {}, IMAGE + ":old")
                self.assertEqual((before, candidate), originals)

    def test_single_container_name_normalization_rejects_explicit_or_invalid_differences(self):
        for name in ("", None, 7, [], {}, "UPPER", "api_name", "-api", "api-", "a" * 64):
            for named_side in ("before", "candidate"):
                with self.subTest(name=name, named_side=named_side):
                    before, _ = fixtures()
                    candidate = copy.deepcopy(before)
                    resource = before if named_side == "before" else candidate
                    resource["spec"]["template"]["spec"]["containers"][0]["name"] = name
                    with self.assertRaisesRegex(RuntimeError, "Runtime configuration changed"):
                        rollout.verify_preserved_configuration(before, candidate, {}, IMAGE + ":old")
        before, _ = fixtures()
        candidate = copy.deepcopy(before)
        before["spec"]["template"]["spec"]["containers"][0]["name"] = "api-1"
        candidate["spec"]["template"]["spec"]["containers"][0]["name"] = "api-2"
        with self.assertRaisesRegex(RuntimeError, "Runtime configuration changed"):
            rollout.verify_preserved_configuration(before, candidate, {}, IMAGE + ":old")

    def test_container_name_omission_does_not_hide_configuration_drift(self):
        changes = (
            (("spec", "containerConcurrency"), 80, "Runtime configuration changed"),
            (("spec", "serviceAccountName"), "another@example.invalid", "Runtime configuration changed"),
            (("spec", "timeoutSeconds"), 300, "Runtime configuration changed"),
            (("spec", "containers", 0, "resources", "limits", "memory"), "1Gi", "Runtime configuration changed"),
            (("spec", "containers", 0, "startupProbe"), {"tcpSocket": {"port": 8080}}, "Runtime configuration changed"),
            (("spec", "containers", 0, "ports"), [{"containerPort": 9090}], "Runtime configuration changed"),
            (("spec", "containers", 0, "command"), ["other-server"], "Runtime configuration changed"),
            (("spec", "containers", 0, "args"), ["--other"], "Runtime configuration changed"),
            (("spec", "containers", 0, "env", 0, "valueFrom", "secretKeyRef", "key"), "8", "Unrequested environment"),
            (("spec", "containers", 0, "env", 6, "value"), "true", "Unrequested environment"),
            (("metadata", "annotations", "run.googleapis.com/cloudsql-instances"), "other:region:db", "Candidate revision settings"),
            (("metadata", "annotations", "run.googleapis.com/vpc-access-connector"), "other-connector", "Candidate revision settings"),
        )
        for path, value, message in changes:
            with self.subTest(path=path):
                before, _ = fixtures()
                candidate = copy.deepcopy(before)
                before["spec"]["template"]["spec"]["containers"][0]["name"] = "api-1"
                target = candidate["spec"]["template"]
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                with self.assertRaisesRegex(RuntimeError, message):
                    rollout.verify_preserved_configuration(before, candidate, {}, IMAGE + ":old")

    def test_container_name_normalization_requires_exactly_one_container(self):
        for old_count, new_count in ((0, 1), (1, 0), (2, 1), (1, 2), (2, 2)):
            with self.subTest(old_count=old_count, new_count=new_count):
                before, _ = fixtures()
                candidate = copy.deepcopy(before)
                before["spec"]["template"]["spec"]["containers"][0]["name"] = "api-1"
                for resource, count in ((before, old_count), (candidate, new_count)):
                    spec = resource["spec"]["template"]["spec"]
                    spec["containers"] = spec["containers"] * count
                with self.assertRaisesRegex(RuntimeError, "Candidate container configuration changed"):
                    rollout.verify_preserved_configuration(before, candidate, {}, IMAGE + ":old")

    def test_serving_baseline_accepts_our_explicit_safety_candidate_but_keeps_secrets_fixed(self):
        service, _ = fixtures()
        revision = {"metadata": {"name": "old-revision", "labels": {"serving.knative.dev/service": rollout.SERVICE},
            "annotations": copy.deepcopy(service["spec"]["template"]["metadata"]["annotations"])},
            "spec": copy.deepcopy(service["spec"]["template"]["spec"])}
        revision["metadata"]["annotations"]["serving.knative.dev/creator"] = "operator@example.invalid"
        env = service["spec"]["template"]["spec"]["containers"][0]["env"]
        safety = rollout.safety_config("true", "vision", PROJECT)
        env.extend({"name": key, "value": value} for key, value in safety.items())
        env.append({"name": "SEENSNAP_RELEASE_COMMIT", "value": COMMIT})
        service["spec"]["template"]["spec"]["containers"][0]["image"] = IMAGE + "@sha256:" + "b" * 64
        with patch.object(rollout, "cloud", return_value=revision) as cloud:
            rollout.verify_serving_baseline(PROJECT, service, set(safety))
            self.assertEqual(cloud.call_args.args[:5], (PROJECT, "run", "revisions", "describe", "old-revision"))
            next(e for e in env if e["name"] == "REVENUECAT_SECRET_API_KEY")["valueFrom"]["secretKeyRef"]["key"] = "latest"
            with self.assertRaisesRegex(RuntimeError, "Unrequested"):
                rollout.verify_serving_baseline(PROJECT, service, set(safety))


if __name__ == "__main__":
    unittest.main()
