# Compose the artwork with genuine native captures

`render-native-captures.cjs` reuses `composition.html` directly. It places original iOS screenshots inside the six approved layouts, preserving their proportions and full screen contents. It does not generate, reconstruct or retouch the app interface. Generated background artwork stays behind the screenshots.

The renderer produces six iPhone and six iPad PNGs, separate contact sheets, and an audit manifest. Output is **artwork for review**. Successful rendering does not establish that a build is deployed, purchases work, catalog images have marketing rights, or Apple has approved anything.

## Inputs

Keep the captures from the native workflow together with its `capture-manifest.json`. Every device needs the six keys `discover`, `swipe`, `concierge`, `scenedna`, `picks`, and `teams`. Example structure:

```text
captures/
  capture-manifest.json
  iphone/discover.png
  iphone/swipe.png
  iphone/concierge.png
  iphone/scenedna.png
  iphone/picks.png
  iphone/teams.png
  ipad/discover.png
  ipad/swipe.png
  ipad/concierge.png
  ipad/scenedna.png
  ipad/picks.png
  ipad/teams.png
```

Manifest contract:

```json
{
  "schema_version": 1,
  "source_commit": "FULL_40_CHARACTER_SOURCE_COMMIT_FROM_CAPTURE_JOB",
  "capture_kind": "ios-simulator",
  "data_kind": "synthetic-fixture",
  "devices": {
    "iphone": {
      "name": "iPhone 17",
      "runtime": "EXACT_IOS_RUNTIME_FROM_SIMCTL",
      "captures": {
        "discover": "iphone/discover.png",
        "swipe": "iphone/swipe.png",
        "concierge": "iphone/concierge.png",
        "scenedna": "iphone/scenedna.png",
        "picks": "iphone/picks.png",
        "teams": "iphone/teams.png"
      }
    }
  }
}
```

This example is documentation, not fabricated capture evidence. The actual workflow supplies the commit, runtime and both device entries. A physical-device capture can declare `capture_kind: "ios-device"` and `data_kind: "controlled-test-account"`.

Accepted originals: portrait iPhone **1206×2622** or **1179×2556**; portrait iPad **2064×2752** or **2048×2732**. Screenshots must be PNG. Final artwork is opaque RGB PNG at **1206×2622** and **2064×2752** respectively. Missing screens, duplicated screenshots, web capture claims, escaped file paths and wrong dimensions stop rendering. This validates the input contract; actual provenance and visible screen correctness still need review.

## Run locally or in the Ubuntu artwork job

Node 20 or later and a working Playwright Chromium installation are needed. Install dependencies separately from the mobile app so its lockfile is unaffected:

```bash
npm install --prefix /tmp/seensnap-artwork-render playwright@1.58.2
export NODE_PATH=/tmp/seensnap-artwork-render/node_modules
/tmp/seensnap-artwork-render/node_modules/.bin/playwright install --with-deps chromium

node docs/app-store-assets/render-native-captures.cjs \
  --captures /absolute/path/to/captures \
  --output /absolute/path/to/new-artwork-output
```

From the standalone kit, use `node render-native-captures.cjs` instead. `--devices iphone` supports a complete six-frame phone set while iPad captures are still pending; the default requires both. `--validate-only` checks inputs without launching Chromium. `--chromium /absolute/path/to/chromium` selects an existing browser executable. `--expected-source-commit FULL_SHA` additionally requires the manifest's source to match the independently verified capture source. The capture job uses its actual checkout SHA; a later renderer-only run must use that original capture SHA, not the newer layout checkout. Pull-request captures can identify GitHub's synthetic merge commit, so read the original manifest and workflow evidence rather than assuming the branch head. The output directory must be new, preventing accidental overwrites. When the capture workflow includes per-image evidence, the renderer verifies its dimensions and SHA256 against the bytes before composing.

Everything runs locally. The browser can load only the local HTML, local font/brand assets and screenshot data. External requests are blocked. Screenshot bytes are never sent to an image generator or web service. No production account credentials or RevenueCat setup are needed for artwork rendering.

## Repeat the native capture run

The repository workflow is `.github/workflows/native-captures.yml`, named **Capture real native App Store screens**. It builds the committed native app on a macOS runner and runs `apps/mobile/capture/store-screenshots.yaml` against an isolated loopback API/PostgreSQL fixture. It captures iPhone and iPad separately. The subsequent Ubuntu job downloads the `seensnap-native-captures` artifact and creates `seensnap-app-store-artwork` using the pinned renderer dependency above.

Record the workflow run URL and exact source commit. Preserve the original `capture-manifest.json`, native PNGs, and generated `artwork-manifest.json` together. A repeated run can vary in rendering, remote poster loading, OS/runtime and dynamic recommendation ordering; the manifests identify those inputs and hashes instead of promising identical pixels across machines.

These automated captures use the real **Debug native app**, existing Debug-only local sign-in, fictitious adult accounts and isolated catalog fixtures. No production sign-in is bypassed and no customer data is used. Native UI is genuine, while backend data is controlled. Do not label these as the TestFlight binary or proof of production service behavior.

The Concierge frame intentionally shows its actual **starting screen**, without submitting a search. The fixture has no AI provider; no successful response, generated explanation or refinement is manufactured. The surrounding copy invites the user to describe a mood and makes no purchase or successful-result claim. A result-based screenshot requires a separate real successful request on the intended release.

## Review outputs

- Open both `REVIEW_*_contact-sheet.png` files to check sequencing and consistent spacing.
- Inspect every full-size `en-US_*.png`: correct page, readable content, no errors/loading overlays, no unrelated personal account data, no unimplemented benefit or misleading match claim.
- The compact tablet header keeps the complete iPad screenshot at approximately 62–63% of the canvas area. Its first frame places the large mark beside the headline; the phone uses approximately 55–59%. These geometry checks do not replace visual inspection of actual rendered captures.
- Preserve the original native capture artifact. `artwork-manifest.json` links every output to its capture hash, source commit, device/runtime and layout/font/brand hashes.
- Verify the six screens against the final intended public build and confirm image/content rights before public upload. Synthetic-fixture captures are genuine native UI rendered with controlled test data; they are not evidence of live server acceptance.
- Upload only selected full-size artwork after review. Contact sheets, manifests and source captures are supporting review material.

Run input-contract tests with `node --test docs/app-store-assets/render-native-captures.test.cjs`. They exercise rejection paths with temporary header-only bytes and never export fake UI or product screenshots.

## Completed set and future re-renders

Native run 49975215091 produced twelve verified originals. Renderer run 49978005715 produced twelve branded RGB PNGs and two contact sheets, visually reviewed. The exact native/capture/artwork sources are recorded in APP_STORE_EXECUTION_DEC16.md.

The renderer-only workflow now uses explicit workflow_dispatch inputs `source_run` and `expected_capture_sha`. Temporary push/replay request files were removed after use so expired artifacts cannot silently affect later runs. Source artifact retention is finite; keep the delivered artwork kit and its unmodified manifests.
