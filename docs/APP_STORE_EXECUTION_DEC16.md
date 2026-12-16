# App Store execution record — December 16, 2026

This record distinguishes saved configuration, checked source and actual deployment. The owner explicitly deferred RevenueCat work during this session.

## Candidate and checks

- PR: https://github.com/elizabethpetersonanne-source/seensnap/pull/21 (draft).
- Tested app/API candidate: `ccab662f2e3cd8133e32085da36105879394fd78`.
- CI: https://github.com/elizabethpetersonanne-source/seensnap/actions/runs/49924983442 — all jobs successful.
- PostgreSQL migrations through 0047 passed; API **364 passed**, mobile client **116 passed**, deployment safety **35 passed**. TypeScript, dependency checks, web export and iOS bundle export passed.
- Subsequent screenshot-template spacing/documentation changes do not change the native app or API source in this candidate.
- No backend deployment, Netlify merge, public App Store submission or new TestFlight distribution was performed in this session.

## Apple settings saved and observed

- Draft listing copy, subtitle, categories (Entertainment / Social Networking), keywords, support/marketing/privacy URLs, copyright and App Review contact details.
- Manual release after approval; free app download; **United States only** public availability. Mac and Vision Pro availability are unchecked.
- Existing Premium group 22642421: monthly `com.seensnap.premium.monthly` and annual `com.seensnap.premium.annual` both level 1.
- Monthly $4.99, annual $39.99 upfront; both US-only, English (US) names/descriptions and review notes saved. No introductory offers. Business/school multi-seat purchasing disabled. Annual monthly-commitment alternative was not configured.
- Privacy policy URL is https://seensnap.app/privacy/; `/privacy-policy/` was not a working page.
- App Privacy declarations, age-rating questionnaire, content-rights declaration, actual screenshots, selected release build and working reviewer sign-in remain incomplete. Subscription review screenshots remain missing. The app and subscriptions are not approved for public release.

## iOS archive completed — Build 5

An iOS App Store candidate was queued through the existing Expo/GitHub connection using the exact checked commit above, `/apps/mobile`, profile `testflight`, environment `preview`, and **automatic submission off**.

- Build: https://expo.dev/accounts/lizzy456/projects/seensnap/builds/0c9db28d-475e-47a1-9790-f3797ff6811a
- Final observed EAS status: **Succeeded**. Version **1.0.0 (5)**, exact source `ccab662f2e3cd8133e32085da36105879394fd78`; signed IPA available.
- Archive completion is verified. **Build 5 has not been submitted to App Store Connect or distributed to TestFlight testers.** No purchase acceptance, native device acceptance or public approval is implied by the successful build.
- The 25,560,024-byte IPA was independently inspected read-only: `com.seensnap.app`, version 1.0.0 (5), iPhone and iPad, minimum iOS 15.1. Signed entitlements include Apple Sign In, production push and TestFlight reporting; debug entitlement is disabled. Selected-photo permission text is present. The associated domain is `seensnapalpha.netlify.app`.
- The archive has no tracking-consent usage description. App/SDK privacy manifests declare no tracking where specified, but these declarations do not establish actual YouTube/provider behavior. The app's empty collected-data manifest is not a basis for selecting “no data collected” in App Store Connect: the API stores account-linked data. Final provider/privacy verification remains required.
- `ITSAppUsesNonExemptEncryption` is absent; complete Apple's export-compliance questionnaire for Build 5 after upload, based on the app's actual encryption use.
- The backend must support the new age/consent flows before this candidate is distributed. Conversely, older native builds cannot grant the new Concierge consent; coordinate the rollout and tester update.
- RevenueCat setup and real purchase testing remain explicitly deferred. If the native purchase key/configuration changes later, another native build may be required.

Once backend compatibility is deployed and verified, use the existing secure submission-credentials procedure from `apps/mobile` and submit this exact completed archive:

```bash
npx --yes eas-cli@latest submit \
  --platform ios \
  --profile testflight \
  --id 0c9db28d-475e-47a1-9790-f3797ff6811a \
  --no-wait \
  --no-auto-testflight-setup
```

Do not use `--latest` or a previous build ID. This command was **not run** in this session. Automatic submission was off for the build; keep TestFlight group assignment/manual distribution separate, after the backend checks. Apple processing or a scheduled upload alone does not mean testers can install it. The older generic command in `testflight-release.md` is historical; this record supplies the exact Build 5 identifier.

## Cloud access blocker

The Google Cloud Console could not be opened in the cloud browser: it returned **HTTP 403**, and one retry returned the same failure. No cloud configuration or deployment was changed. This is evidence of blocked browser access, not a diagnosis of the runtime service or the account's IAM permissions. Authorized Cloud Shell access or another working authenticated cloud route is still needed for the reviewed backend rollout and live checks.

## Artwork

`docs/app-store-assets/composition.html` and its adjacent assets form a portable screenshot studio with six frame designs for iPhone and iPad, local capture selection and opaque RGB PNG export. The separate generated hero and SceneDNA background are decorative artwork, not actual app screenshots. No placeholder or generated UI was uploaded to Apple. Real captures from the accepted native candidate and content-rights confirmation remain required. See `APP_STORE_ASSETS.md` and `assets/app-store/artwork/README.md` for capture requirements and provenance.

Expo's Simulator sessions page showed that cloud simulators are available only on paid plans; New simulator was disabled for this account. No plan upgrade or simulator charge was authorized or performed. Use an available local iOS simulator or accepted device build for real captures.

## Still external

RevenueCat wiring and subscription lifecycle tests; cloud configuration including photo safety and Apple account-deletion credentials; staged backend rollout; iPhone/iPad acceptance and native captures; provider/privacy audit and Stefan's policy approval; content-rights confirmation; secure reviewer access; final metadata and submission. Do not interpret passing CI or saved prices as proof that any of these live checks passed.
