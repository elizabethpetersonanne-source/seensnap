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

SCREENS = ("discover", "swipe", "concierge", "scenedna", "picks", "teams")
PHONE_PREFERENCES = ("iPhone 17", "iPhone 16 Pro", "iPhone 16", "iPhone 15 Pro", "iPhone 15")
TABLET_PREFERENCES = ("iPad Pro 13-inch (M5)", "iPad Pro 13-inch (M4)", "iPad Pro (12.9-inch) (6th generation)")
EXPECTED_SIZES = {"iphone": {(1206, 2622), (1179, 2556)}, "ipad": {(2064, 2752), (2048, 2732)}}


def validate_simulator_entitlements(entitlements: dict) -> None:
    """Validate Xcode's *Simulated.xcent, not its empty Simulator code-sign plist."""
    identifier = entitlements.get("application-identifier", "")
    groups = entitlements.get("keychain-access-groups", [])
    if not identifier.endswith(".com.seensnap.app") and not any(group.endswith(".com.seensnap.app") for group in groups):
        raise ValueError("Simulator app lacks its application identity for real Keychain access.")


def choose_device(inventory: dict, family: str) -> dict:
    preferences = PHONE_PREFERENCES if family == "iphone" else TABLET_PREFERENCES
    candidates = []
    for runtime, devices in inventory.get("devices", {}).items():
        if ".iOS-" not in runtime:
            continue
        version = tuple(int(part) for part in runtime.split(".iOS-")[-1].split("-"))
        for device in devices:
            if device.get("isAvailable") and device.get("name") in preferences:
                candidates.append((preferences.index(device["name"]), tuple(-v for v in version), {
                    "name": device["name"], "runtime": runtime, "udid": device["udid"],
                }))
    if not candidates:
        raise RuntimeError(f"No supported {family} simulator available; do not resize an unrelated device capture.")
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
        "xcode": command("xcodebuild", "-version", capture=True),
        "maestro": command("maestro", "--version", capture=True),
        "workflow_run": f"{os.environ.get('GITHUB_SERVER_URL', '')}/{os.environ.get('GITHUB_REPOSITORY', '')}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}",
        "devices": {},
    }
    for family in ("iphone", "ipad"):
        device = choose_device(inventory, family)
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
