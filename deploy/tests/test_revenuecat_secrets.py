import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1]))
import revenuecat_secrets as rc


class SecretProvisioningTests(unittest.TestCase):
    def setUp(self):
        self.output = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.output))
        self.enterContext(patch.object(rc.sys.stdin, "isatty", return_value=True))
        self.ask = self.enterContext(patch.object(rc.getpass, "getpass"))
        self.enterContext(patch.object(rc.subprocess, "run", side_effect=self.gcloud))
        self.key, self.token = "sk_" + "x" * 32, "ab" * 32
        self.ask.side_effect = [self.key]
        self.generate = self.enterContext(patch.object(rc.secrets, "token_hex", return_value=self.token))
        self.runner = rc.RUNNER
        self.project_number = rc.NUMBER
        self.versions = {}
        self.writes = []
        self.grants = []

    def gcloud(self, argv, *, input, env, **kwargs):
        self.assertNotIn(self.key, str(argv))
        self.assertNotIn(self.token, str(argv))
        self.assertIn("--project=seensnap-staging", argv)
        base = f"projects/{rc.NUMBER}/secrets/"
        command = argv[1:3]
        if command == ["projects", "describe"]:
            data = {"projectNumber": self.project_number, "projectId": rc.PROJECT}
        elif command == ["run", "services"]:
            data = {"metadata": {"name": rc.SERVICE},
                    "spec": {"template": {"spec": {"serviceAccountName": self.runner}}}}
        elif command == ["secrets", "list"]:
            data = [{"name": base + name, "labels": {"provisioner": rc.LABEL}} for name in self.versions]
        elif argv[1:4] == ["secrets", "versions", "list"]:
            data = [{"name": base + argv[4] + "/versions/" + str(v), "state": state}
                    for v, state in self.versions[argv[4]].items()]
        elif command == ["secrets", "create"]:
            self.assertIn("--data-file=-", argv)
            self.assertIn(f"--labels=provisioner={rc.LABEL}", argv)
            self.assertEqual(env["CLOUDSDK_CORE_DISABLE_FILE_LOGGING"], "true")
            self.assertEqual(env["CLOUDSDK_CORE_LOG_HTTP"], "false")
            self.assertNotIn(argv[3], self.versions)
            self.writes.append((argv[3], input))
            self.versions[argv[3]] = {1: "ENABLED"}
            data = None
        elif command == ["secrets", "add-iam-policy-binding"]:
            self.assertIn(f"--member=serviceAccount:{rc.RUNNER}", argv)
            self.assertIn("--role=roles/secretmanager.secretAccessor", argv)
            self.grants.append(argv[3])
            data = None
        else:
            self.fail(f"Unexpected operation: {command}")
        return subprocess.CompletedProcess(argv, 0, json.dumps(data).encode(), b"")

    def test_read_only_checks_do_not_prompt_write_or_grant(self):
        rc.provision(apply=False, grant=False)
        self.ask.assert_not_called()
        self.generate.assert_not_called()
        self.assertFalse(self.writes or self.grants)

    def test_pipes_credentials_only_to_create_and_does_not_grant_by_default(self):
        rc.provision(apply=True, grant=False)
        self.ask.assert_called_once()
        self.assertEqual(self.writes, [(rc.API, self.key.encode()), (rc.TOKEN, self.token.encode())])
        self.generate.assert_called_once_with(32)
        self.assertEqual(self.grants, [])
        self.assertNotIn(self.key, self.output.getvalue())
        self.assertNotIn(self.token, self.output.getvalue())

    def test_partial_run_reuses_first_secret_and_access_rerun_never_rekeys(self):
        self.versions[rc.API] = {1: "ENABLED"}
        rc.provision(apply=True, grant=False)
        rc.provision(apply=True, grant=True)
        self.ask.assert_not_called()
        self.generate.assert_called_once_with(32)
        self.assertEqual(self.writes, [(rc.TOKEN, self.token.encode())])
        self.assertEqual(self.grants, [rc.API, rc.TOKEN])

    def test_rejects_wrong_project_or_runner_before_prompt(self):
        for self.project_number, self.runner in [("123", rc.RUNNER), (rc.NUMBER, "other")]:
            with self.assertRaises(rc.Stop):
                rc.provision(apply=True, grant=True)
        self.ask.assert_not_called()
        self.assertFalse(self.writes or self.grants)

    def test_does_not_repair_or_grant_ambiguous_versions(self):
        for versions in ({}, {1: "DISABLED"}, {1: "ENABLED", 2: "ENABLED"}):
            self.versions[rc.API] = versions
            with self.assertRaises(rc.Stop):
                rc.provision(apply=True, grant=True)
        self.ask.assert_not_called()
        self.assertFalse(self.writes or self.grants)

    def test_invalid_inputs_never_leave_a_partial_secret(self):
        for value in ("appl_" + "x" * 32, self.key * 2, self.key + "\n" + self.key,
                      "", "sk_•••••", "sk_short", "Bearer " + self.token):
            self.ask.side_effect = [value]
            with self.assertRaises(rc.Stop) as caught:
                rc.provision(apply=True, grant=True)
            self.assertNotIn(self.key, str(caught.exception) + self.output.getvalue())
        self.assertFalse(self.writes or self.grants)
        self.generate.assert_not_called()

    def test_refuses_noninteractive_input(self):
        with patch.object(rc.sys.stdin, "isatty", return_value=False), self.assertRaises(rc.Stop):
            rc.provision(apply=True, grant=True)
        self.ask.assert_not_called()
        self.assertFalse(self.writes or self.grants)

    def test_terminal_interruptions_stop_before_any_write_without_echoing_details(self):
        for error, reason in ((KeyboardInterrupt, "cancelled"), (EOFError, "input ended"),
                              (OSError, "read hidden input"), (rc.getpass.GetPassWarning, "read hidden input")):
            with self.subTest(error=error):
                self.ask.side_effect = [error(self.key)]
                with self.assertRaisesRegex(rc.Stop, reason) as caught:
                    rc.provision(apply=True, grant=True)
                self.assertNotIn(self.key, str(caught.exception) + self.output.getvalue())
                self.assertFalse(self.writes or self.grants)
                self.generate.assert_not_called()
