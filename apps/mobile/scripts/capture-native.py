#!/usr/bin/env python3
"""Capture actual Debug iOS UI against the isolated screenshot fixture.

No production sessions, fixture injection into UI, or screenshot modification.
Only the GitHub macOS capture job calls this; pure helpers remain testable on Linux.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tarfile

SCREENS = ("discover", "swipe", "concierge", "scenedna", "picks", "teams")
PHONE_PREFERENCES = ("iPhone 17", "iPhone 16 Pro", "iPhone 16", "iPhone 15 Pro", "iPhone 15")
TABLET_PREFERENCES = ("iPad Pro 13-inch (M5)", "iPad Pro 13-inch (M4)", "iPad Pro (12.9-inch) (6th generation)")
NATIVE_INPUT_PATHS = ["apps/mobile/ios", "apps/mobile/package.json", "apps/mobile/package-lock.json",
                      "apps/mobile/app.config.js", "apps/mobile/app.json", "apps/mobile/scripts/prepare-native-ios.py"]
EXPECTED_SIZES = {"iphone": {(1206, 2622), (1179, 2556)}, "ipad": {(2064, 2752), (2048, 2732)}}


def validate_replay_build(metadata: dict, expected_source: str, native_digest: str, archive_digest: str) -> None:
    """Fail closed before reusing a Debug archive from this repository's CI."""
    if not re.fullmatch(r"[0-9a-f]{40}", expected_source) or metadata.get("source_commit") != expected_source:
        raise ValueError("Preserved simulator app source does not match the explicit replay request.")
    if (metadata.get("schema_version") != 1 or metadata.get("configuration") != "Debug"
            or metadata.get("platform") != "iphonesimulator"
            or metadata.get("api") != "http://127.0.0.1:8000/api/v1"
            or metadata.get("signing") != "local-ad-hoc-no-Apple-certificate"):
        raise ValueError("Only the isolated locally signed Debug Simulator app may be replayed.")
    if metadata.get("native_input_paths") != NATIVE_INPUT_PATHS or metadata.get("native_input_digest") != native_digest:
        raise ValueError("Native inputs changed; request a fresh native build instead of replaying this app.")
    if not re.fullmatch(r"[0-9a-f]{64}", archive_digest) or metadata.get("archive_sha256") != archive_digest:
        raise ValueError("Preserved simulator archive digest does not match its source metadata.")


def restore_simulator_build(artifact: Path, temporary: Path, expected_source: str) -> None:
    metadata = json.loads((artifact / "simulator-build-source.json").read_text())
    archive = artifact / "seensnap-simulator-app.tar.gz"
    native_tree = subprocess.check_output(["git", "ls-tree", "-r", "HEAD", "--", *NATIVE_INPUT_PATHS])
    validate_replay_build(metadata, expected_source, hashlib.sha256(native_tree).hexdigest(),
                          hashlib.sha256(archive.read_bytes()).hexdigest())
    destination = temporary / "seensnap-derived/Build/Products/Debug-iphonesimulator"
    destination.mkdir(parents=True, exist_ok=False)
    with tarfile.open(archive, "r:gz") as bundle:
        members = bundle.getmembers()
        if not members or any(Path(member.name).parts[0] != "SeenSnap.app" for member in members):
            raise ValueError("Preserved archive contains files outside the expected app bundle.")
        # data filtering rejects traversal, devices and escaping links while
        # retaining ordinary bundle symlinks and executable permission bits.
        bundle.extractall(destination, filter="data")
    for name in ("seensnap-simulator-app.tar.gz", "simulator-build-source.json", "simulator-entitlements.plist"):
        shutil.copyfile(artifact / name, temporary / name)
    print(f"Reusing verified native Simulator archive from {expected_source}; current JavaScript comes from this checkout.")


def validate_simulator_entitlements(entitlements: dict) -> None:
    """Validate Xcode's *Simulated.xcent, not its empty Simulator code-sign plist."""
    identifier = entitlements.get("application-identifier", "")
    groups = entitlements.get("keychain-access-groups", [])
    if not identifier.endswith(".com.seensnap.app") and not any(group.endswith(".com.seensnap.app") for group in groups):
        raise ValueError("Simulator app lacks its application identity for real Keychain access.")


def choose_device(inventory: dict, family: str, sdk_version: str | None = None) -> dict:
    preferences = PHONE_PREFERENCES if family == "iphone" else TABLET_PREFERENCES
    candidates = []
    sdk = tuple(int(part) for part in sdk_version.split(".")[:2]) if sdk_version else None
    for runtime, devices in inventory.get("devices", {}).items():
        if ".iOS-" not in runtime:
            continue
        version = tuple(int(part) for part in runtime.split(".iOS-")[-1].split("-"))
        # Runner inventories can contain runtimes newer than the selected Xcode.
        # XCTest from Xcode16/SDK18 must not drive an iOS26 device merely because
        # simctl lists it. Keep the real app and its test driver SDK compatible.
        if sdk and version[:2] > sdk:
            continue
        for device in devices:
            if device.get("isAvailable") and device.get("name") in preferences:
                candidates.append((preferences.index(device["name"]), tuple(-v for v in version), {
                    "name": device["name"], "runtime": runtime, "udid": device["udid"],
                }))
    if not candidates:
        raise RuntimeError(f"No supported {family} simulator compatible with SDK {sdk_version} is available; do not resize an unrelated device capture.")
    return min(candidates, key=lambda candidate: candidate[:2])[2]


def png_size(path: Path) -> tuple[int, int]:
    header = path.read_bytes()[:24]
    if len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        raise ValueError(f"Not a PNG: {path}")
    return struct.unpack(">II", header[16:24])


def collect_captures(artifacts: Path, output: Path, family: str) -> tuple[dict, dict]:
    captures, evidence = {}, {}
    (output / family).mkdir(parents=True, exist_ok=True)
    for screen in SCREENS:
        sources = list(artifacts.rglob(f"{screen}.png"))
        if len(sources) != 1:
            raise RuntimeError(f"Expected one actual {screen} screenshot; found {len(sources)}.")
        size = png_size(sources[0])
        if size not in EXPECTED_SIZES[family]:
            raise RuntimeError(f"Unsupported {family} capture dimensions: {size}")
        destination = output / family / f"{screen}.png"
        shutil.copyfile(sources[0], destination)
        captures[screen] = destination.relative_to(output).as_posix()
        evidence[screen] = {"width": size[0], "height": size[1], "sha256": hashlib.sha256(destination.read_bytes()).hexdigest()}
    return captures, evidence


def command(*args: str, capture: bool = False) -> str:
    result = subprocess.run(args, text=True, check=True, capture_output=capture)
    return result.stdout.strip() if capture else ""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != "darwin" or os.environ.get("GITHUB_ACTIONS") != "true":
        raise SystemExit("Native capture is restricted to the isolated GitHub macOS job.")
    if os.environ.get("EXPO_PUBLIC_API_BASE_URL") != "http://127.0.0.1:8000/api/v1" or os.environ.get("EXPO_PUBLIC_ENABLE_DEV_AUTH") != "true":
        raise SystemExit("Capture must use the isolated loopback API and existing Debug-only sign-in.")
    if not args.app.is_dir():
        raise SystemExit("Built native simulator app is missing.")
    source_commit = command("git", "rev-parse", "HEAD", capture=True)
    if not re.fullmatch(r"[0-9a-f]{40}", source_commit):
        raise SystemExit("Cannot establish source provenance.")
    mobile = Path(__file__).resolve().parents[1]
    args.output.mkdir(parents=True, exist_ok=False)
    inventory = json.loads(command("xcrun", "simctl", "list", "devices", "available", "--json", capture=True))
    sdk_version = command("xcrun", "--sdk", "iphonesimulator", "--show-sdk-version", capture=True)
    manifest = {
        "schema_version": 1, "source_commit": source_commit,
        "capture_kind": "ios-simulator", "data_kind": "synthetic-fixture",
        "app_bundle_id": "com.seensnap.app", "configuration": "Debug",
        "fixture": "local PostgreSQL, fictitious adult account, fixed real catalog metadata on loopback provider, actual application scorer; no production data or AI outputs",
        "screen_states": {
            "concierge": "starting-screen-no-search-no-AI-output",
            "discover": "real-scorer-for-you-from-fixed-catalog-and-synthetic-taste",
            "swipe": "real-scorer-card-from-fixed-catalog-and-synthetic-taste",
            "scenedna": "real-profile-derived-from-synthetic-taste-signals",
            "picks": "synthetic-account-real-saved-ratings-and-ranking",
            "teams": "fictitious-private-team-with-real-catalog-titles",
        },
        "simulator_sdk": sdk_version,
        "xcode": command("xcodebuild", "-version", capture=True),
        "maestro": command("maestro", "--version", capture=True),
        "workflow_run": f"{os.environ.get('GITHUB_SERVER_URL', '')}/{os.environ.get('GITHUB_REPOSITORY', '')}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}",
        "devices": {},
    }
    native_metadata = json.loads((Path(os.environ["RUNNER_TEMP"]) / "simulator-build-source.json").read_text())
    manifest["native_build_source_commit"] = native_metadata["source_commit"]
    manifest["native_archive_sha256"] = native_metadata["archive_sha256"]
    manifest["native_input_digest"] = native_metadata["native_input_digest"]
    for family in ("iphone", "ipad"):
        device = choose_device(inventory, family, sdk_version)
        print(f"Capturing {family}: {device['name']} on {device['runtime']} with SDK {sdk_version}", flush=True)
        udid = device["udid"]
        subprocess.run(["xcrun", "simctl", "shutdown", udid], capture_output=True, check=False)
        command("xcrun", "simctl", "erase", udid)
        command("xcrun", "simctl", "boot", udid)
        command("xcrun", "simctl", "bootstatus", udid, "-b")
        try:
            command("xcrun", "simctl", "status_bar", udid, "override", "--time", "9:41", "--dataNetwork", "wifi", "--wifiMode", "active", "--wifiBars", "3", "--batteryState", "charged", "--batteryLevel", "100")
            command("xcrun", "simctl", "ui", udid, "appearance", "dark")
            command("xcrun", "simctl", "install", udid, str(args.app.resolve()))
            artifacts = args.output / "maestro" / family
            command("maestro", "--device", udid, "test", "--test-output-dir", str(artifacts.resolve()), str(mobile / "capture" / "store-screenshots.yaml"))
            captures, evidence = collect_captures(artifacts, args.output, family)
            manifest["devices"][family] = {**device, "captures": captures, "evidence": evidence}
            (args.output / "capture-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        finally:
            command("xcrun", "simctl", "shutdown", udid)


if __name__ == "__main__":
    main()
