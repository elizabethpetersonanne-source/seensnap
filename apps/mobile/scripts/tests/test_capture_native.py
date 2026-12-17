import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "capture-native.py"
spec = importlib.util.spec_from_file_location("capture_native", SCRIPT)
capture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capture)


def device(name, udid="example", available=True):
    return {"name": name, "udid": udid, "isAvailable": available}


class NativeCaptureTests(unittest.TestCase):
    def test_replay_requires_exact_source_native_inputs_and_archive(self):
        metadata = {
            "schema_version": 1, "source_commit": "a" * 40,
            "configuration": "Debug", "platform": "iphonesimulator",
            "api": "http://127.0.0.1:8000/api/v1",
            "signing": "local-ad-hoc-no-Apple-certificate",
            "native_input_paths": capture.NATIVE_INPUT_PATHS,
            "native_input_digest": "b" * 64, "archive_sha256": "c" * 64,
        }
        capture.validate_replay_build(metadata, "a" * 40, "b" * 64, "c" * 64)
        for key, value in {
            "source_commit": "d" * 40, "configuration": "Release",
            "api": "https://production.example/api/v1", "platform": "iphoneos",
            "signing": "Apple Distribution", "native_input_paths": [],
            "native_input_digest": "d" * 64, "archive_sha256": "d" * 64,
        }.items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                capture.validate_replay_build({**metadata, key: value}, "a" * 40, "b" * 64, "c" * 64)

    def test_uses_simulated_application_identity_not_empty_signing_plist(self):
        capture.validate_simulator_entitlements({"application-identifier": "7Z8CYNB749.com.seensnap.app"})
        with self.assertRaises(ValueError):
            capture.validate_simulator_entitlements({})
        with self.assertRaises(ValueError):
            capture.validate_simulator_entitlements({"application-identifier": "FAKETEAMID.com.unrelated.app"})

    def test_preferred_phone_uses_latest_available_runtime(self):
        inventory = {"devices": {
            "com.apple.CoreSimulator.SimRuntime.iOS-18-0": [device("iPhone 16 Pro", "older")],
            "com.apple.CoreSimulator.SimRuntime.iOS-26-0": [device("iPhone 16 Pro", "newer"), device("iPhone 17 Pro Max")],
            "com.apple.CoreSimulator.SimRuntime.tvOS-26-0": [device("iPhone 17", "wrong-platform")],
        }}
        self.assertEqual(capture.choose_device(inventory, "iphone")["udid"], "newer")

    def test_rejects_newer_runtime_than_active_xcode_sdk(self):
        inventory = {"devices": {
            "com.apple.CoreSimulator.SimRuntime.iOS-26-2": [device("iPhone 17", "too-new")],
            "com.apple.CoreSimulator.SimRuntime.iOS-18-5": [device("iPhone 16 Pro", "compatible")],
        }}
        self.assertEqual(capture.choose_device(inventory, "iphone", "18.5")["udid"], "compatible")
        self.assertEqual(capture.choose_device(inventory, "iphone", "26.2")["udid"], "too-new")
        with self.assertRaises(RuntimeError):
            capture.choose_device(inventory, "iphone", "17.5")

    def test_refuses_unavailable_or_wrong_screenshot_class(self):
        inventory = {"devices": {"com.apple.CoreSimulator.SimRuntime.iOS-26-0": [
            device("iPhone 17", available=False), device("iPhone 17 Pro Max"), device("iPad mini (A17 Pro)")
        ]}}
        for family in ("iphone", "ipad"):
            with self.assertRaises(RuntimeError):
                capture.choose_device(inventory, family)

    def test_copies_originals_and_records_native_dimensions_and_digests(self):
        with tempfile.TemporaryDirectory() as directory:
            source, output = Path(directory) / "source", Path(directory) / "output"
            source.mkdir()
            # Minimal IHDR headers suffice to exercise collection; this is not
            # rendered artwork or a screenshot fixture offered to App Store.
            payload = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 1206, 2622)
            for screen in capture.SCREENS:
                (source / f"{screen}.png").write_bytes(payload)
            files, evidence = capture.collect_captures(source, output, "iphone")
            self.assertEqual(set(files), set(capture.SCREENS))
            self.assertEqual(evidence["swipe"]["width"], 1206)
            self.assertEqual(len(evidence["swipe"]["sha256"]), 64)
            self.assertEqual((output / files["swipe"]).read_bytes(), payload)

    def test_missing_or_ambiguous_capture_fails_instead_of_substituting(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.mkdir()
            with self.assertRaises(RuntimeError):
                capture.collect_captures(source, Path(directory) / "output", "iphone")
            for folder in (source / "one", source / "two"):
                folder.mkdir()
                (folder / "discover.png").touch()
            with self.assertRaises(RuntimeError):
                capture.collect_captures(source, Path(directory) / "output", "iphone")


if __name__ == "__main__":
    unittest.main()
