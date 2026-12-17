# App Store execution record — December 16, 2026

This record distinguishes saved configuration, checked source and actual deployment. The owner explicitly deferred RevenueCat work during this session.

## Candidate and checks

- PR: https://github.com/elizabethpetersonanne-source/seensnap/pull/21 (draft).
- Current published candidate: **`1ded3828134f01b0e5d4a769f77df2917b85d375`**, including authentication recovery. Its **17 focused recovery tests passed** and independent review completed. Full verification https://github.com/elizabethpetersonanne-source/seensnap/actions/runs/49969752120 **completed successfully**: API **395 passed**, mobile **138 passed**, deployment safety **44 passed**. Migrations through 0047, typecheck, dependency checks, web export and iOS export passed. All twelve native screenshots and twelve branded compositions are now complete and visually reviewed; see Artwork below. The replacement EAS archive **succeeded as version 1.0.0 (7)** below; independent static archive inspection passed.
- Previously tested app/API candidate: `ccab662f2e3cd8133e32085da36105879394fd78`.
- Previous CI: https://github.com/elizabethpetersonanne-source/seensnap/actions/runs/49924983442 — all jobs successful. PostgreSQL migrations through 0047 passed; API **364 passed**, mobile client **116 passed**, deployment safety **35 passed**. TypeScript, dependency checks, web export and iOS bundle export passed for that source.
- Follow-up source beginning `9c1cd579` passed verification https://github.com/elizabethpetersonanne-source/seensnap/actions/runs/49964069378: API **377 passed**, mobile **121 passed**, deployment safety **35 passed**. It includes the native trailer/privacy changes, encryption declaration and native capture pipeline.
- Previous completed CI source: **`a4d523603d8b07fd0fedf1fff97ca193ddc398ab`**. Verification https://github.com/elizabethpetersonanne-source/seensnap/actions/runs/49965698067 **completed successfully, all three jobs**. Do not substitute the earlier candidate's test totals for this run.
- Additional focused local evidence: backend/deployment helper checks **44 passed**, moderation checks **31 passed**, recorded separately from CI totals.
- First native capture attempt https://github.com/elizabethpetersonanne-source/seensnap/actions/runs/49964069589 passed Xcode compilation but **failed before sign-in**. Its real diagnostic image shows startup/Keychain entitlement error `-34018` in the unsigned simulator capture build. A capture-only correction followed; this historical attempt produced no usable screenshots and did not establish a failure in the signed EAS archive.
- Second attempt https://github.com/elizabethpetersonanne-source/seensnap/actions/runs/49967372587 also passed native compilation/signing, then stopped at an incorrect capture-helper verification guard before UI capture. Xcode had embedded the simulator application identifier correctly; the helper inspected the empty ordinary signing plist instead of the simulator entitlement section. The guard was subsequently corrected and the native app archive preserved for the successful replay recorded below. **Neither prior attempt produced usable marketing captures; no placeholder or synthetic app interface has been substituted.**
- **Build 6 succeeded and passed static archive inspection**, but is now **superseded/on hold**: a subsequent source audit found session verification can delete Keychain sessions after transient `/auth/me` failures. The correction is now published in candidate `1ded3828134f01b0e5d4a769f77df2917b85d375` with focused tests/review passed. Full CI and replacement Build 7 are now complete; its static evidence is recorded below.
- No backend deployment, Netlify merge, public App Store submission or new TestFlight distribution was performed in this session.

## Apple settings saved and observed

TestFlight Test Information was also saved and verified: expanded beta description, feedback support@seensnap.com, marketing https://seensnap.app/ and privacy https://seensnap.app/privacy/. Existing redacted beta-review credentials were left untouched/unverified; release review credentials remain blank. No invitations or tester distribution occurred.

- Draft listing copy, subtitle, categories (Entertainment / Social Networking), keywords, support/marketing/privacy URLs, copyright and App Review contact details.
- Listing version changed from `1.0` to **`1.0.0`**, saved and verified against the version heading and disabled Save control, matching the native version format.
- App Review Notes draft for version 1.0.0 was saved and verified by the disabled Save control. It describes adult confirmation/onboarding, titles, separate AI consent, Free/Premium/lifetime behavior, deletion and report/block flows. Its final paragraph explicitly states that submission preparation is incomplete and requires the final build, working review login and purchase acceptance before submission. Review username/password remain blank; no usable reviewer access is claimed.
- Manual release after approval; free app download; **United States only** public availability. Mac and Vision Pro availability are unchecked.
- Existing Premium group 22642421: monthly `com.seensnap.premium.monthly` and annual `com.seensnap.premium.annual` both level 1.
- Monthly $4.99, annual $39.99 upfront; both US-only, English (US) names/descriptions and review notes saved. No introductory offers. Business/school multi-seat purchasing disabled. Annual monthly-commitment alternative was not configured.
- Privacy policy URL is https://seensnap.app/privacy/; `/privacy-policy/` was not a working page.
- App Privacy has a **partial, unpublished draft**: 17 data types selected; **13 detailed sections completed**: Name, Email Address, Contacts, Emails or Text Messages, Photos or Videos, Customer Support, Other User Content, Search History, Other Data, Coarse Location, User ID, Performance Data and Other Diagnostic Data. The two diagnostics sections were saved and verified as App Functionality only, linked to identity, not used for tracking. Device ID, Purchase History, Product Interaction and Advertising Data remain incomplete.
- Automatic approval review rejected saving Device ID purposes for advertising and analytics because the provider usage was not sufficiently verified. Those answers were not saved; App Privacy was not published. Resolve the specific provider evidence and validate the new archive before completing the draft.
- The age-rating questionnaire, content-rights declaration, final release visual approval, selected release build and working reviewer sign-in remain incomplete. Screenshot upload was completed and verified on December 17. Subscription review screenshots remain missing. The app and subscriptions are not approved for public release.
- On **December 17**, the **iPhone Dynamic Island medium (1206×2622)** and **iPad 13-inch (2064×2752)** English (US) galleries each retained **6 of 10** screenshots after reload. Both sets are ordered **01 Discover, 02 Swipe, 03 Concierge, 04 SceneDNA, 05 My Picks, 06 Watch Teams**. Save was disabled, confirming autosave. The earlier unverified upload attempt is resolved; final release visual approval and content-rights confirmation remain pending.
- The **December 17 Add Build picker lists only Builds 2, 3 and 4; Build 7 is absent**. No release build was selected, and no app version was submitted or released.
- The existing internal TestFlight group shows **Build Distribution: “Automatic for Xcode Builds”**. No edit control was shown, no setting was changed, and no group was deleted. Build 4 remains in internal/external testing; Builds 5, 6 and 7 are not uploaded. **Build 6 is superseded and must not be uploaded.** The inspected replacement Build 7 must still wait for coordinated backend/tester release or verified disablement of automatic distribution. `--no-auto-testflight-setup` does not disable existing Apple automation.

## Replacement iOS archive — Build 7 completed and inspected

- EAS build: https://expo.dev/accounts/lizzy456/projects/seensnap/builds/dbdfe0fc-f8ca-45aa-a5ac-db0147b296b0
- Exact source: **`1ded3828134f01b0e5d4a769f77df2917b85d375`**; iOS, `/apps/mobile`, profile `testflight`, environment `preview`.
- Observed EAS state: **Succeeded**, version **1.0.0 (7)**. Build duration **4 minutes 21 seconds**, total **4 minutes 49 seconds**. The downloaded IPA is **25,553,683 bytes**. Automatic submission was **off**.
- Full source CI and independent read-only static archive inspection passed. SHA256: `8e52cf417cb09ec3241ee544e890617fd38d18d7b6e51525ce17e20274c870ad`. Identity: `com.seensnap.app`, version `1.0.0 (7)`, iPhone and iPad, minimum iOS 15.1. Team/application identifiers, signing profile and entitlements match the inspected Build 6 archive; debug entitlement is false. `ITSAppUsesNonExemptEncryption=false` is present. The 14 privacy manifests are unchanged: 13 explicitly declare no tracking, one omits that key, and declared tracking-domain arrays are empty. These statements do not certify actual provider behavior or live acceptance.
- The Hermes bundle contains the new reconnect/retry recovery text, absent from Build 6. This confirms the inspected bundle contains the new recovery code; string presence alone does not prove runtime recovery.
- **Build 7 has not been uploaded to Apple or distributed to testers.** Its exact guarded local-key upload command is prepared in `APP_STORE_LAUNCH_DEC16.md`, under an explicit **HOLD** for backend/tester coordination or verified disablement of Apple automatic internal distribution. The command has not been executed. Device, subscription and provider/privacy acceptance remain separate.

## Inspected Build 6 archive — superseded/on hold

- EAS build: https://expo.dev/accounts/lizzy456/projects/seensnap/builds/3eda2f45-c1aa-43e9-82d6-f14f7e16da21
- Exact source: **`a4d523603d8b07fd0fedf1fff97ca193ddc398ab`**; iOS, profile `testflight`, environment `preview`.
- Observed EAS state: **Succeeded**, version **1.0.0 (6)**, build duration **4 minutes 11 seconds**. The downloaded IPA is **25,549,397 bytes**. Automatic submission was **off**.
- Independent read-only archive inspection completed. SHA256: `4224fd0a72293fa3b0dd00d867f527c7584e1f2ae7b5dfad7934d8d896f0dcec`. Identity: `com.seensnap.app`, version `1.0.0 (6)`, iPhone and iPad, minimum iOS 15.1, built with iPhoneOS 26.1 / Xcode 26.1.
- Profile and signed executable entitlements match team `7Z8CYNB749` and the app identifier. Debug entitlement is false; TestFlight reporting, production push, Apple Sign In and `seensnapalpha.netlify.app` associated links are present. Profile expiration: November 15, 2027.
- `ITSAppUsesNonExemptEncryption=false` is present. Selected-photo permission text is present; camera/microphone and ATT usage descriptions are absent. The JS archive contains the configured API and `youtube-nocookie.com`; Expo Updates is disabled.
- Fourteen privacy manifests were found: 13 explicitly declare no tracking; AsyncStorage omits that key. All declared tracking-domain arrays are empty. These manifests do not establish actual provider data processing or justify “no data collected.” RevenueCat’s generic purchase-history manifest does not override SeenSnap’s use of account-linked customer UUIDs.
- Static archive checks passed, but a later source-level authentication defect supersedes this candidate. **Do not upload or distribute Build 6.** Corrected candidate source, full CI and replacement Build 7 are now complete, as recorded above. Live/native-device, purchase lifecycle and provider/privacy acceptance remain separate. Build 6 has not been uploaded or distributed.
- Expo project credentials were checked for `com.seensnap.app`: **no remote App Store Connect submission key is assigned**. The prior key is a local owner file, not an available automatic upload credential. The earlier guarded local-key submission command was not executed and has been removed from the handoff because this archive is superseded. The prepared replacement command now names inspected Build 7 only and remains on hold. No new key, credential workflow or remote assignment was created.
- The authentication fix and replacement archive now have source/static verification. Provider/privacy configuration, backend compatibility and device acceptance remain required before release. Do not use `--latest` or reuse an older successful archive.

## Historical iOS archive — Build 5

This earlier App Store archive used source `ccab662f2e3cd8133e32085da36105879394fd78`, `/apps/mobile`, profile `testflight`, environment `preview`, and **automatic submission off**.

- Build: https://expo.dev/accounts/lizzy456/projects/seensnap/builds/0c9db28d-475e-47a1-9790-f3797ff6811a
- Final observed EAS status: **Succeeded**. Version **1.0.0 (5)**, exact source `ccab662f2e3cd8133e32085da36105879394fd78`; signed IPA available.
- Archive completion is verified. **Build 5 has not been submitted to App Store Connect or distributed to TestFlight testers.** No purchase acceptance, native device acceptance or public approval is implied by the successful build.
- The 25,560,024-byte IPA was independently inspected read-only: `com.seensnap.app`, version 1.0.0 (5), iPhone and iPad, minimum iOS 15.1. Signed entitlements include Apple Sign In, production push and TestFlight reporting; debug entitlement is disabled. Selected-photo permission text is present. The associated domain is `seensnapalpha.netlify.app`.
- The archive has no tracking-consent usage description. App/SDK privacy manifests declare no tracking where specified, but these declarations do not establish actual YouTube/provider behavior. The app's empty collected-data manifest is not a basis for selecting “no data collected” in App Store Connect: the API stores account-linked data. Final provider/privacy verification remains required.
- `ITSAppUsesNonExemptEncryption` is absent in Build 5. The new source explicitly declares `false`, backed by the source review in `EXPORT_ENCRYPTION_REVIEW.md`; that change only takes effect in a newly built archive.
- Build 5 predates the current trailer/privacy changes. **Do not submit or distribute it as the final launch candidate.** Its successful archive and inspection are historical evidence only.
- The backend must support the new age/consent flows before a compatible candidate is distributed. Conversely, older native builds cannot grant the new Concierge consent; coordinate the rollout and tester update.
- RevenueCat setup and real purchase testing remain explicitly deferred. If the native purchase key/configuration changes later, another native build may be required.

The completed source verification, native capture/rendering and verified screenshot upload do not constitute Apple binary upload or TestFlight distribution. The completed EAS candidate above has been statically inspected; live acceptance remains separate.

## Cloud access blocker

The Google Cloud Console and direct Cloud Shell route could not be opened in the cloud browser: **HTTP 403** persisted after retry. No cloud configuration or backend deployment was changed. This is evidence of blocked browser access, not a diagnosis of the runtime service or the account's IAM permissions. Authorized Cloud Shell access or another working authenticated cloud route is still needed for the reviewed backend rollout and live checks.

A separate public API read now confirms the **old backend is still serving**: health returned HTTP 200 with commit `076568566f93c4f4d33e3332abbd951ac4f40fab`, revision `seensnap-api-staging-beta-076568566f-1796004182`. A database-backed missing-title probe returned the expected HTTP 404 / Title Not Found. These observations are limited endpoint checks, not acceptance of the new candidate or proof that the loading problem is resolved. Remote request timing samples are not device benchmarks or a root-cause diagnosis. No deployment occurred.

## Artwork

Native capture run49975215091/artifact17081520679 succeeded for all twelve genuine screens; artwork run49978005715/artifact17081866011 succeeded for all twelve branded outputs and two contact sheets. Native product source: `1ded3828134f01b0e5d4a769f77df2917b85d375`; capture/Metro source: `5135d5568f42ea48dc9292b1fb3a86febbc8a442`; layout source: `565e545ab9fe7088a0113ec0215b4a7bb47c7bc8`.

The real Debug iOS app ran with fictitious adult accounts against an isolated local API/database and fixed catalog. iPhone16Pro/iOS18.5 outputs are1206×2622 RGB; iPadPro13-inch(M4)/iOS18.5 outputs are2064×2752 RGB. All12 source and output hashes, decoded dimensions and RGB format were verified, and every screen plus both contact sheets was visually reviewed. Original screenshots and manifests are unchanged. No invented app UI, production customer data, diagnostics or binaries are in the delivered kit.

Discover shows actual Trending content; its caption makes no personalized-match claim. Swipe retains its real Limited match data label. Concierge shows its genuine starting screen without a fabricated AI result. SceneDNA, Picks and Teams use actual app behavior over synthetic data. These are not TestFlight photos or live acceptance evidence.

`SeenSnap_App_Store_Artwork_Kit.zip` is saved as Library version3 with the verified December 17 Apple upload status. It includes all originals, full-resolution compositions, contact sheets, original manifests and a separate review record; all twelve image bytes and hashes are unchanged. Public content-rights confirmation remains pending.

**Apple screenshot upload completed December 17:** all six iPad images (2064×2752) and all six iPhone images (1206×2622) were uploaded to the English (US) listing. After reload, both galleries retained **6 of 10 App Screenshots**, in order **01 Discover, 02 Swipe, 03 Concierge, 04 SceneDNA, 05 My Picks, 06 Watch Teams**; Save was disabled because the assets had autosaved. This resolves the earlier transport failure. Final release visual approval and public content-rights confirmation remain pending. Screenshot completion does not submit or release the app, upload Build 7, or complete subscription paywall review images.

The embedded renderer is pinned to Ubuntu24.04. Temporary replay requests and the one-off renderer push trigger were removed; future renderer-only runs take explicit dispatch inputs. Real capture flow/helper/fixture triggers remain. No release verification gate was removed.

## Still external

RevenueCat wiring and subscription lifecycle tests; cloud configuration including photo safety and Apple account-deletion credentials; staged backend rollout; physical iPhone/iPad acceptance and final release visual approval; provider/privacy audit and Stefan's policy approval; content-rights confirmation; secure reviewer access; final metadata and submission. Do not interpret passing CI or saved prices as proof that any of these live checks passed.
