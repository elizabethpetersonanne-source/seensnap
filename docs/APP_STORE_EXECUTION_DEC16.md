# App Store execution record — December 16, 2026

This record distinguishes saved configuration, checked source and actual deployment. The owner explicitly deferred RevenueCat work during this session.

## Candidate and checks

- PR: https://github.com/elizabethpetersonanne-source/seensnap/pull/21 (draft).
- Previously tested app/API candidate: `ccab662f2e3cd8133e32085da36105879394fd78`.
- Previous CI: https://github.com/elizabethpetersonanne-source/seensnap/actions/runs/49924983442 — all jobs successful. PostgreSQL migrations through 0047 passed; API **364 passed**, mobile client **116 passed**, deployment safety **35 passed**. TypeScript, dependency checks, web export and iOS bundle export passed for that source.
- Current follow-up source begins `9c1cd579`; it includes native trailer/privacy changes, the encryption declaration and the actual-native capture pipeline. Verification https://github.com/elizabethpetersonanne-source/seensnap/actions/runs/49964069378 **completed successfully**: API **377 passed**, mobile **121 passed**, deployment safety **35 passed**.
- Additional local backend/helper checks **44 passed** and moderation checks **31 passed**; those follow-up changes are pending publication at this record update and are distinct from the completed CI run above.
- Native capture https://github.com/elizabethpetersonanne-source/seensnap/actions/runs/49964069589 is **still building**. No successful native capture or artwork artifact is claimed yet.
- These changes require a **new native archive** after checks pass. Build 5 is a historical archive and is not the current submission candidate.
- No backend deployment, Netlify merge, public App Store submission or new TestFlight distribution was performed in this session.

## Apple settings saved and observed

- Draft listing copy, subtitle, categories (Entertainment / Social Networking), keywords, support/marketing/privacy URLs, copyright and App Review contact details.
- Listing version changed from `1.0` to **`1.0.0`**, saved and verified against the version heading and disabled Save control, matching the native version format.
- Manual release after approval; free app download; **United States only** public availability. Mac and Vision Pro availability are unchecked.
- Existing Premium group 22642421: monthly `com.seensnap.premium.monthly` and annual `com.seensnap.premium.annual` both level 1.
- Monthly $4.99, annual $39.99 upfront; both US-only, English (US) names/descriptions and review notes saved. No introductory offers. Business/school multi-seat purchasing disabled. Annual monthly-commitment alternative was not configured.
- Privacy policy URL is https://seensnap.app/privacy/; `/privacy-policy/` was not a working page.
- App Privacy has a **partial, unpublished draft**: 17 data types selected. Detail answers are completed for Name, Email Address, Contacts, Emails or Text Messages, Photos or Videos, Customer Support, Other User Content, Search History, Other Data, Coarse Location and User ID. Device ID, Purchase History, Product Interaction, Advertising Data, Performance Data and Other Diagnostic Data remain incomplete.
- Automatic approval review rejected saving Device ID purposes for advertising and analytics because the provider usage was not sufficiently verified. Those answers were not saved; App Privacy was not published. Resolve the specific provider evidence and validate the new archive before completing the draft.
- The age-rating questionnaire, content-rights declaration, actual screenshots, selected release build and working reviewer sign-in remain incomplete. Subscription review screenshots remain missing. The app and subscriptions are not approved for public release.
- The live screenshot slots confirm **iPhone Dynamic Island medium (1206×2622 accepted)** and **iPad 13-inch**. No screenshots have been uploaded; genuine artifacts and review are still pending.

## Historical iOS archive — Build 5

An iOS App Store candidate was queued through the existing Expo/GitHub connection using the exact checked commit above, `/apps/mobile`, profile `testflight`, environment `preview`, and **automatic submission off**.

- Build: https://expo.dev/accounts/lizzy456/projects/seensnap/builds/0c9db28d-475e-47a1-9790-f3797ff6811a
- Final observed EAS status: **Succeeded**. Version **1.0.0 (5)**, exact source `ccab662f2e3cd8133e32085da36105879394fd78`; signed IPA available.
- Archive completion is verified. **Build 5 has not been submitted to App Store Connect or distributed to TestFlight testers.** No purchase acceptance, native device acceptance or public approval is implied by the successful build.
- The 25,560,024-byte IPA was independently inspected read-only: `com.seensnap.app`, version 1.0.0 (5), iPhone and iPad, minimum iOS 15.1. Signed entitlements include Apple Sign In, production push and TestFlight reporting; debug entitlement is disabled. Selected-photo permission text is present. The associated domain is `seensnapalpha.netlify.app`.
- The archive has no tracking-consent usage description. App/SDK privacy manifests declare no tracking where specified, but these declarations do not establish actual YouTube/provider behavior. The app's empty collected-data manifest is not a basis for selecting “no data collected” in App Store Connect: the API stores account-linked data. Final provider/privacy verification remains required.
- `ITSAppUsesNonExemptEncryption` is absent in Build 5. The new source explicitly declares `false`, backed by the source review in `EXPORT_ENCRYPTION_REVIEW.md`; that change only takes effect in a newly built archive.
- Build 5 predates the current trailer/privacy changes. **Do not submit or distribute it as the final launch candidate.** Its successful archive and inspection are historical evidence only.
- The backend must support the new age/consent flows before a compatible candidate is distributed. Conversely, older native builds cannot grant the new Concierge consent; coordinate the rollout and tester update.
- RevenueCat setup and real purchase testing remain explicitly deferred. If the native purchase key/configuration changes later, another native build may be required.

After the follow-up source passes verification, create and inspect a fresh archive and record its exact source SHA and EAS build ID here. Only then prepare a submission command for that verified archive. Backend compatibility and device acceptance remain required before tester distribution. Do not use `--latest` or reuse the Build 5 identifier merely because its IPA exists. The completed verification and in-progress capture run do not constitute a new archive, Apple upload or TestFlight distribution.

## Cloud access blocker

The Google Cloud Console and direct Cloud Shell route could not be opened in the cloud browser: **HTTP 403** persisted after retry. No cloud configuration or backend deployment was changed. This is evidence of blocked browser access, not a diagnosis of the runtime service or the account's IAM permissions. Authorized Cloud Shell access or another working authenticated cloud route is still needed for the reviewed backend rollout and live checks.

## Artwork

`docs/app-store-assets/composition.html` and its adjacent assets form a portable screenshot studio with six frame designs for iPhone and iPad, local capture selection and opaque RGB PNG export. The separate generated hero and SceneDNA background are decorative artwork, not actual app screenshots. No placeholder or generated UI was uploaded to Apple. Real captures from the accepted native candidate and content-rights confirmation remain required. See `APP_STORE_ASSETS.md` and `assets/app-store/artwork/README.md` for capture requirements and provenance.

The current native-capture run builds the real Debug iOS application on a GitHub macOS runner, using fictitious adult accounts and a disposable loopback API/database. Its subsequent artwork job composes six genuine screen captures per device and records source/device/runtime/hash provenance. **The run is still in progress; no successful capture or rendered-output claim is made yet.** The Concierge frame is its genuine starting screen; no AI response or paid-benefit result is fabricated. Debug simulator fixture captures are not proof of live backend, TestFlight or purchase acceptance.

Expo's Simulator sessions page showed that cloud simulators are available only on paid plans; New simulator was disabled for this account. No Expo plan upgrade or simulator charge was authorized or performed. The GitHub native-capture workflow is the chosen alternate route; actual output still requires inspection against the final intended public build.

## Still external

RevenueCat wiring and subscription lifecycle tests; cloud configuration including photo safety and Apple account-deletion credentials; staged backend rollout; iPhone/iPad acceptance and native captures; provider/privacy audit and Stefan's policy approval; content-rights confirmation; secure reviewer access; final metadata and submission. Do not interpret passing CI or saved prices as proof that any of these live checks passed.
