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

Expo's Apple devices screen for `lizzy456` showed no registered devices on December 17. A registration link was prepared in the account's Apple devices UI for SeenSnap LLC, team `7Z8CYNB749`. The user must enroll the actual iPhone/iPad. Do not publish the registration link or device identifiers in the repository.

After enrollment:
1. Verify the intended devices in Expo.
2. Configure/refresh the internal provisioning profile using the existing Apple team credentials; do not request or paste private-key contents.
3. Build the exact reviewed commit with `npx --yes eas-cli@latest build --platform ios --profile candidate-device`. For noninteractive provisioning, EAS CLI 19.1+ supports `--non-interactive --refresh-ad-hoc-provisioning-profile` with a team App Store Connect API key and registered devices. Owner-local credentials may be supplied through `EXPO_ASC_API_KEY_PATH`, `EXPO_ASC_KEY_ID` and `EXPO_ASC_ISSUER_ID`.
4. Inspect the archive's bundle ID, provisioning device list, release auth flags and embedded tagged API URL before installing.
5. Record the actual build ID and device acceptance; profile preparation alone is not a successful build.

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
