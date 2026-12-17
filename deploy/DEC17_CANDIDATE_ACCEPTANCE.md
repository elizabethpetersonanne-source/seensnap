# Candidate acceptance handoff — December 17, 2026

## Deployed candidate; live traffic unchanged

The operator completed the candidate-only rollout of `d38fff39cfdc588817c8cb6da7b18c5e6703aaa2`. Cloud Vision API was enabled beforehand. The rollout receipt reports database backup/migration, structural checks, and no promotion.

- Candidate revision: `seensnap-api-staging-beta-d38fff39cf-1797541115`
- Cloud Build: `6ab77794-61f5-46e4-8adf-7337baef0b4c`
- Immutable image: `us-central1-docker.pkg.dev/seensnap-staging/seensnap/seensnap-api@sha256:4c40ea9ef0fe51b31689c99448632ccdb08c573711809f0566f3f0cd1c31fff9`
- Candidate API: https://beta-d38fff39cf-1797541115---seensnap-api-staging-7znwtd6zta-uc.a.run.app/api/v1
- Current user traffic: 100% to `seensnap-api-staging-beta-076568566f-1796004182`
- Candidate age enforcement: true.
- RevenueCat and billing configuration: unchanged; purchase verification remains outstanding.

Independent public checks returned HTTP 200 at each backend's `/health`, with the expected candidate/current commits and revisions. Both missing-title database reads returned the expected HTTP 404 with `Title not found`. These limited network checks are not signed-in acceptance or a controlled device-performance benchmark. Do not claim that loading slowness is resolved from them.

## Controlled device build

`apps/mobile/eas.json` now contains `candidate-device`, extending `testflight` but using internal/ad-hoc distribution and the exact tagged candidate API URL above. It retains release authentication, the existing Apple bundle/team, and disabled developer sign-in. Auto-increment is disabled for this diagnostic build; the store profile is unchanged. The diagnostic may display the same version/build number as Build 7, so identify acceptance evidence by the exact EAS build ID and embedded candidate URL, not the displayed version alone.

This diagnostic archive must not be submitted to App Store Connect. It is for registered test devices and talks to the shared live database. Use designated disposable accounts for deletion or persistent age-restriction tests. Do not mark Elizabeth's account under 18 or grant consent for her.

One intended iPhone is now enrolled and verified for SeenSnap LLC, team `7Z8CYNB749`. Additional devices must be enrolled and included in provisioning before they can install this diagnostic build. Do not publish registration links or device identifiers in the repository.

For the first ad-hoc provisioning setup, run `npx --yes eas-cli@latest build --platform ios --profile candidate-device` interactively. Supply the verified owner-local `EXPO_ASC_API_KEY_PATH`, `EXPO_ASC_KEY_ID`, `EXPO_ASC_ISSUER_ID`, `EXPO_APPLE_TEAM_ID` and `EXPO_APPLE_TEAM_TYPE` values, then select the intended registered devices and complete profile creation. Keep private-key contents local. Use `--non-interactive --refresh-ad-hoc-provisioning-profile` for subsequent profile refreshes only after this initial setup is complete.

Before installation, inspect the completed archive's bundle ID, provisioning device list, release authentication flags and embedded tagged API URL. Record acceptance against the exact EAS build ID; provisioning or build scheduling alone does not establish successful installation or device acceptance.

Following successful interactive signing setup, EAS build `06845e5f-db45-40d1-8020-29ee7f35fb4b` was started from source `ebe85a678e6bf8f9afcec3356f10e55c40785791`, using profile `candidate-device` and version **1.0.0 (7)**. No App Store submission was requested. The build succeeded, and the downloaded IPA was inspected:
- Bundle: `com.seensnap.app`; version **1.0.0 (7)**; Apple team `7Z8CYNB749`.
- Ad-hoc provisioning contains exactly one device, matching the enrolled iPhone. `get-task-allow=false` and `ProvisionsAllDevices=false`.
- The compiled Hermes bundle contains the exact tagged candidate API URL and does not contain the stable API URL.
- `ITSAppUsesNonExemptEncryption=false`; Expo Updates are disabled.
- IPA size: **21,128,013 bytes**; SHA-256: `1130ec1646a8f0458fc7458109b3da4f6e7ac8f732fcc24ac1942d368df23a6d`.
- The reviewed build profile disables developer authentication. A bytecode string scan alone does not independently prove the compiled login-gate behavior; verify the real sign-in screen on-device.

Installation and signed-in device acceptance remain pending. Install from the exact EAS build page on the enrolled iPhone. This diagnostic uses the same bundle ID as TestFlight and replaces that installation on the phone; do not delete the existing app to test the update path. On iOS 16+, ad-hoc builds require the owner to enable Developer Mode on the device if not already enabled. See https://docs.expo.dev/guides/ios-developer-mode/. No installation or consent has been performed on the owner's behalf.


Build 7 (`dbdfe0fc-f8ca-45aa-a5ac-db0147b296b0`, source `1ded3828134f01b0e5d4a769f77df2917b85d375`) still targets the stable API URL and is not uploaded. Its app runtime is unchanged by the deployment-helper fix or this additional build profile. It cannot test the candidate URL as built. Upload/distribution must be coordinated with backend compatibility; do not upload it now against the old API and assume its new age flow will work.

## Required acceptance

- Existing and fresh sign-in; session recovery after a transient server failure; Google and Apple sign-in.
- Adult confirmation in the actual UI; access to account deletion remains available when restricted. Negative under-age/deletion tests use disposable accounts only.
- Discover, Swipe and My Picks: cold/warm timings, swipe smoothness, correct saves, ranking persistence and account isolation.
- Concierge: user reviews the Google disclosure; decline/revoke prevent personal provider calls; allow yields a real result and refinement. Failed searches must not consume the free allowance.
- A benign selected-photo upload with explicit per-upload consent; provider response and runtime service-account access must be demonstrated. Enabling Vision alone is insufficient.
- Report/block and appropriate account-removal behavior, without deleting real accounts or others' content.

Before promotion, have compatible clients available and a coordinated upgrade plan. Existing older clients cannot show the new age/AI/photo dialogs. Do not use `--compatible-clients-ready` until its underlying evidence is recorded. The tested Cloud Build can later be reused with the guarded rollout's exact `--reuse-build 6ab77794-61f5-46e4-8adf-7337baef0b4c --build-commit d38fff39cfdc588817c8cb6da7b18c5e6703aaa2` checks; this is not an instruction to promote now.

References: https://docs.expo.dev/build/internal-distribution/ and `deploy/DEC16_NONBILLING_ROLLOUT.md`.

## App Store Connect audit — December 17, 2026

A read-only live review confirmed that submission setup is not complete:

- Saved: six iPhone and six iPad screenshots; name, subtitle, categories, description, keywords, support/marketing URLs, review contact and draft review notes.
- Saved: US-only app availability and manual release after approval.
- Created: monthly and annual Premium products at service level 1 in group `22642421`, with English display names, descriptions and review notes. Both remain Prepare for Submission; both subscription review screenshots are missing.
- Incomplete: age-rating questionnaire and content-rights declaration.
- Incomplete: four privacy detail sections — Device ID, Purchase History, Product Interaction and Advertising Data. Thirteen other sections are populated; Publish is disabled. Existing selections still require verification against final SDK/provider behavior before publication.
- Incomplete: reviewer username/password (sign-in required is selected), and final store build upload/selection. The release version remains Prepare for Submission.
- RevenueCat and billing/server-notification setup remain excluded by the owner's instruction. Purchase readiness is not established by creating Apple product records.

This audit did not submit the app, publish privacy declarations, change credentials, or change production traffic.
