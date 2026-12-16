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

## iOS build queued

An iOS App Store candidate was queued through the existing Expo/GitHub connection using the exact checked commit above, `/apps/mobile`, profile `testflight`, environment `preview`, and **automatic submission off**.

- Build: https://expo.dev/accounts/lizzy456/projects/seensnap/builds/0c9db28d-475e-47a1-9790-f3797ff6811a
- Observed status after creation: **Queued, Free Tier Queue**, waiting for an available worker.
- This is not a completed archive, uploaded TestFlight build, purchase-verified release or public approval. Check its final status and build number before any submission command.
- The backend must support the new age/consent flows before this candidate is distributed. Conversely, older native builds cannot grant the new Concierge consent; coordinate the rollout and tester update.
- RevenueCat setup and real purchase testing remain explicitly deferred. If the native purchase key/configuration changes later, another native build may be required.

## Artwork

`docs/app-store-assets/composition.html` and its adjacent assets form a portable screenshot studio with six frame designs for iPhone and iPad, local capture selection and opaque RGB PNG export. The separate generated hero and SceneDNA background are decorative artwork, not actual app screenshots. No placeholder or generated UI was uploaded to Apple. Real captures from the accepted native candidate and content-rights confirmation remain required. See `APP_STORE_ASSETS.md` and `assets/app-store/artwork/README.md` for capture requirements and provenance.

## Still external

RevenueCat wiring and subscription lifecycle tests; cloud configuration including photo safety and Apple account-deletion credentials; staged backend rollout; iPhone/iPad acceptance and native captures; provider/privacy audit and Stefan's policy approval; content-rights confirmation; secure reviewer access; final metadata and submission. Do not interpret passing CI or saved prices as proof that any of these live checks passed.
