# SeenSnap launch handoff — December 16, 2026

This is the execution record for the App Store release, not a certification of live purchases or a claim that the release is approved. Read alongside `APP_STORE_LAUNCH_NOV29.md`. Final policy changes are proposed separately in `POLICY_REVIEW_DEC16.md`.

## Approved release

| Item | Release decision |
| --- | --- |
| Public storefront | United States; free download |
| Account eligibility | Adults 18+; all accounts confirm, including existing lifetime members |
| Free features | Personalized Swipe/For You and SceneDNA, ratings/rankings, lists, Social, Watch Teams |
| Free Concierge | Three successful searches per UTC calendar month; failed, empty and idempotently retried searches do not consume another search |
| Premium | Unlimited normal personal-use Concierge searches and follow-up refinements; no deliberately weaker Free recommendations |
| Monthly | $4.99, `com.seensnap.premium.monthly` |
| Annual | $39.99 upfront, `com.seensnap.premium.annual`; recommended; same benefits |
| Trial | None at launch |
| Existing members | Complimentary lifetime Premium for the approved existing cohort; no Apple subscription or automatic charge |
| Release control | Manual public release after Apple approval and acceptance |

Founder cohort interpretation in migration 0045 is accounts created before **2026-11-30 05:00:00 UTC**, the end of November 29 in New York. This is an explicit day-boundary interpretation of “everyone currently on the platform,” not a recorded exact minute of the request. Audit the migration result before promising individual access. The migration excludes demo/deleted/ineligible states according to its guards. It does not grant lifetime access to later signups. Later temporary beta grants remain during testing and have a separate reviewed expiry step.

A naturally expired beta grant does **not** disqualify an otherwise eligible existing account. That account receives the separate lifetime benefit while its historical beta expiry remains unchanged. Revoked, unverified or explicitly withdrawn complimentary access is not restored by this migration.

## What has evidence, and what does not

- A December 16 public API read confirms backend **076568566f93c4f4d33e3332abbd951ac4f40fab** still serving: health HTTP 200, revision `seensnap-api-staging-beta-076568566f-1796004182`. A database-backed missing-title probe returned the expected HTTP 404. These limited endpoint reads do not prove candidate deployment, native acceptance or resolution of slow loading. Earlier migration/structural-pass, 100%-traffic and concurrency-4 output remains historical configuration evidence; no new cloud configuration or deployment occurred.
- Its status output showed Vertex / `gemini-3.5-flash-lite` / `us` and no RevenueCat secret key, webhook token, app ID or product allowlist. Billing was not verified operational. Re-read the serving revision before configuring release.
- The launch changes add age eligibility, founder grants, consent before sharing personal Concierge context with Google, purchase synchronization improvements and moderation. The previous source **`a4d523603d8b07fd0fedf1fff97ca193ddc398ab`** passed all three jobs in [verification run 49965698067](https://github.com/elizabethpetersonanne-source/seensnap/actions/runs/49965698067). These remain **candidate source changes** pending cloud deployment and device acceptance; completed static archive inspection is recorded below.
- Current published candidate **`1ded3828134f01b0e5d4a769f77df2917b85d375`** includes the authentication recovery correction. **17 focused tests and independent review passed**. Full [verification run 49969752120](https://github.com/elizabethpetersonanne-source/seensnap/actions/runs/49969752120) succeeded: **395 API, 138 mobile and 44 deployment safety tests passed**, along with migrations through 0047, typecheck, dependency checks, web and iOS exports. Twelve native captures and twelve branded iPhone/iPad layouts are complete, hash-validated and visually reviewed. On December 17, all twelve English (US) screenshots were uploaded and verified saved in App Store Connect: six iPhone images and six iPad images. Final release visual approval and public content-rights confirmation remain pending. Replacement EAS archive [dbdfe0fc-f8ca-45aa-a5ac-db0147b296b0](https://expo.dev/accounts/lizzy456/projects/seensnap/builds/dbdfe0fc-f8ca-45aa-a5ac-db0147b296b0) **succeeded as version 1.0.0 (7)** from this exact source, iOS `/apps/mobile`, profile `testflight`, environment `preview`, automatic submission off. Its 25,553,683-byte IPA passed independent static inspection, SHA256 `8e52cf417cb09ec3241ee544e890617fd38d18d7b6e51525ce17e20274c870ad`; identity/signing, encryption declaration and unchanged privacy manifests were checked. The Hermes bundle contains the new recovery text. No Apple binary upload or TestFlight distribution occurred. This is source/build progress, not deployment or device acceptance.
- Fresh iOS/TestFlight-profile archive [3eda2f45-c1aa-43e9-82d6-f14f7e16da21](https://expo.dev/accounts/lizzy456/projects/seensnap/builds/3eda2f45-c1aa-43e9-82d6-f14f7e16da21) **succeeded as version 1.0.0 (6)** from that exact source with environment `preview` and automatic submission off. Its 25,549,397-byte IPA passed independent static inspection, but a subsequent authentication source defect makes **Build 6 superseded/on hold**. The corrected candidate, full CI and replacement Build 7 are now complete as recorded above. Static inspection did not establish runtime authentication, live purchases or provider processing. No Apple binary upload or tester distribution has occurred. Build 5 is historical and should not be submitted as the final launch candidate. The separate native screenshot workflow compiled twice but stopped first on simulator Keychain entitlements and then on an incorrect capture-helper verification guard, despite successful signing. The subsequent corrected native capture run49975215091 and renderer49978005715 succeeded. The earlier failed attempts produced no usable marketing images; no placeholder UI was substituted.
- Stefan reported Paid Apps Agreement, banking, W-9, DSA trader verification and Small Business Program complete. Only investigate a new Apple notice; do not repeat these applications.
- Root verified existing Apple group **22642421**, monthly product **6840814219**, annual product **6840813823**, matching the approved product IDs. Both are level 1. Store configuration progress is recorded below; verify both are complete before submission.

## App Store Connect working record

Root's browser session on December 16 saved listing description, promotional text, keywords, copyright, subtitle and manual-release selection, with Entertainment and Social Networking categories. The correct privacy/support URLs and authorized review contact are saved. App download price is $0 with US base price. Public availability is one country (United States, available on app release); automatic future-country availability is off. Mac and Vision Pro availability are disabled.

The version 1.0.0 App Review Notes draft is also saved/verified. It explains the candidate flows and explicitly warns that the final release build, working review login and purchase acceptance must be supplied before submission. Username/password fields remain blank; the draft is not proof of review readiness.

The group English (US) name, both product localizations and review notes are saved. Both products are level 1, US-only, personal-only, with no introductory offers: $4.99 monthly and $39.99 annually upfront. Annual does not use a monthly-payment commitment alternative. Actual paywall review screenshots, tested review account access and the final build remain outstanding.

**App Privacy is partially saved as an unpublished draft:** 17 types selected; 13 detailed sections completed for Name, Email Address, Contacts, Emails or Text Messages, Photos or Videos, Customer Support, Other User Content, Search History, Other Data, Coarse Location, User ID, Performance Data and Other Diagnostic Data. The diagnostics sections are verified saved as App Functionality only, linked to identity, not used for tracking. Device ID, Purchase History, Product Interaction and Advertising Data remain incomplete. Automatic approval review rejected saving Device ID advertising/analytics purposes because provider usage was insufficiently verified; no App Privacy publication occurred. Archive/provider verification is still required. The age questionnaire remains incomplete and uncertified. See `APP_STORE_EXECUTION_DEC16.md` for the current source, archive and completed artwork upload status.

Use these tested public URLs (HTTPS and content verified December 16):

| Field | URL | Evidence |
| --- | --- | --- |
| Marketing | https://seensnap.app/ | HTTP 200 |
| Support | https://seensnap.app/support/ | HTTP 200; real support/help page with support@seensnap.com |
| Privacy | https://seensnap.app/privacy/ | HTTP 200; substantive policy, effective November 22, version 3.0 |
| Service terms | https://seensnap.app/terms/ | HTTP 200; substantive terms, same version |
| Subscription terms | https://seensnap.app/subscription-terms/ | HTTP 200; substantive subscription/fair-use terms |

**Do not use `/privacy-policy/`: it returned HTTP 404.** In-app `/privacy` and `/terms` redirect to the correct trailing-slash pages. Search retrieval failed to access these pages, but direct certificate-validated HTTPS succeeded; the findings above are based on the actual responses and page text.

The website already prints the Miami office address. That does not establish that Apple's Lake Mary registered/trader record is wrong. Stefan must confirm the correct business record before any change.

## Screenshot upload verified — December 17, 2026

All twelve branded screenshots are saved for **English (U.S.)** in App Store Connect:

| Gallery | Dimensions | Saved count |
| --- | --- | --- |
| iPhone with Dynamic Island (medium display) | 1206 × 2622 | 6 of 10 |
| iPad 13-inch display | 2064 × 2752 | 6 of 10 |

Both galleries were inspected again after reloading. Each retained six images, and Save was disabled, confirming the uploaded assets had autosaved. Both sets are ordered **01 Discover, 02 Swipe, 03 Concierge, 04 SceneDNA, 05 My Picks, 06 Watch Teams**. The previous unverified upload attempt is resolved.

This completes screenshot upload, not public release visual approval or confirmation of content rights. Subscription paywall review images remain separate and outstanding. The December 17 Add Build picker lists only **Builds 2, 3 and 4**; **Build 7 is absent**. No app version was submitted or released.

## Build 7 upload command — HOLD for coordinated release

**Do not run this command yet.** Build 7 has passed source CI and static archive inspection, but no live/device acceptance or backend deployment is implied. Upload must wait for coordinated backend compatibility and tester readiness, or for Apple automatic internal distribution to be disabled and that change verified before an upload intended to remain undistributed. Distribution to testers always requires backend compatibility. **Never upload or distribute the superseded Build 6.**

The existing internal TestFlight group was inspected and shows **“Automatic for Xcode Builds”** under Build Distribution, with no edit control shown. No setting was changed and no group was deleted. Build 4 remains in internal/external testing; Builds 5, 6 and 7 have not been uploaded. The EAS `--no-auto-testflight-setup` flag does not override existing Apple automation, so this command cannot promise upload without tester distribution. [Apple documents automatic versus manual internal distribution](https://developer.apple.com/help/app-store-connect/test-a-beta-version/add-internal-testers/).

Expo project credentials for `com.seensnap.app` have **no remote App Store Connect submission key assigned**. This uses only the previously authorized owner-local Cloud Shell key. The command checks the local file and app/team, supplies the exact inspected Build 7 ID, and restores `eas.json` afterward. It has **not** been executed. No new key, credential workflow or remote assignment was created; no private key contents belong in Git or chat.

After the hold is resolved, run in the owner's authenticated Cloud Shell checkout:

```bash
(
set -e
cd ~/seensnap-release/apps/mobile

python3 - <<'PY'
import json
import subprocess
from pathlib import Path

key = Path.home() / "AuthKey_H7XZT5CV9U.p8"
if not key.is_file():
    raise SystemExit("Apple key file is missing from your Cloud Shell home folder.")

path = Path("eas.json")
original = path.read_bytes()
config = json.loads(original)
ios = config["submit"]["testflight"]["ios"]
if str(ios.get("ascAppId")) != "6835181142" or ios.get("appleTeamId") != "7Z8CYNB749":
    raise SystemExit("Unexpected Apple app or team. Stop and check the release checkout.")

ios.update({
    "ascApiKeyPath": str(key),
    "ascApiKeyId": "H7XZT5CV9U",
    "ascApiKeyIssuerId": "5c35dec5-62d7-48b8-9eff-f636ea07ad2a"
})
try:
    path.write_text(json.dumps(config, indent=2) + "\n")
    subprocess.run([
        "npx", "--yes", "eas-cli@latest", "submit",
        "--platform", "ios",
        "--profile", "testflight",
        "--id", "dbdfe0fc-f8ca-45aa-a5ac-db0147b296b0",
        "--non-interactive",
        "--no-wait",
        "--no-auto-testflight-setup"
    ], check=True)
finally:
    path.write_bytes(original)
PY
)
```

The exact candidate is `1ded3828134f01b0e5d4a769f77df2917b85d375`, version **1.0.0 (7)**. Do not substitute `--latest` or an older archive. Follow `deploy/DEC16_NONBILLING_ROLLOUT.md`; keep strict age enforcement off until compatible clients are available. This handoff changes no backend or RevenueCat settings. Apple processing, tester assignment and public review/release are separate steps.

## Remaining work that actually blocks a paid public launch

| Gate | Completion evidence | Owner |
| --- | --- | --- |
| Launch candidate | Reviewed final SHA; PostgreSQL migration/API CI, client tests, typecheck, native export; fresh EAS store build | Engineering |
| Backend configuration | Correct serving SHA; billing credentials and webhook; exact products; beta auto-grant false; photo safety enabled; age gate true after compatible clients available | Engineering + cloud operator |
| RevenueCat | Apple app connected, credentials validated, both products on `premium`, current offering packages mapped, restore behavior compatible with account binding | Engineering + account operator |
| Apple subscription setup | Both localized products same group/level; approved US prices/availability; no intro; actual paywall review screenshots; products added with app version | App Store operator |
| Purchase and restore | Recorded monthly/annual sandbox lifecycle evidence using designated SeenSnap accounts; no lifetime grant masking failures | Team + Engineering |
| Reviewer access | Working normal OAuth review account; its SeenSnap UUID in sandbox test allowlist; no human OTP dependency; synthetic data only | Account operator + Engineering |
| Public experience | iPhone/iPad startup, Discover, Swipe, My Picks, purchases, privacy, moderation, deletion and links tested against exact candidate | Team |
| Policies/privacy | Stefan approves deltas; public pages updated; App Privacy reflects app + SDK behavior including trailer WebViews | Stefan + Engineering |
| Human safety operations | Named operator can inspect reports, remove content/suspend users, handle urgent safety reports and appeals; working support inbox | SeenSnap |
| Store package | Twelve screenshots are saved; final release visual approval, correct build, age/content answers, privacy details, contact phone, notes and rights evidence remain required; no missing metadata | App Store operator |

An AI-cost dashboard, website redesign and future Premium benefits are not prerequisites. Candidate code adds structured AI usage logging and a read-only aggregate report; it has not yet produced verified live economics for this release. Configure basic spend/error alerts and reconcile estimated usage with actual billing.

## RevenueCat and cloud wiring

- App identity: bundle `com.seensnap.app`, App Store ID `6835181142`, team `7Z8CYNB749`; Expo project `e4706328-2b26-4812-87c4-08a17bac292e` owned by `lizzy456`.
- One entitlement `premium`; one current offering with monthly and annual packages. Use the existing products, not duplicates. The app retrieves localized StoreKit prices.
- Configure RevenueCat's Apple purchase credentials directly in its dashboard. The key used to upload a TestFlight build is not proof that purchase verification is configured. Never put `.p8` contents or secret API keys in the repository/chat.
- Configure the native public key `EXPO_PUBLIC_REVENUECAT_APPLE_KEY` in the EAS preview environment used by the `testflight` profile. This is the variable read by `src/lib/purchases.native.ts`.
- Backend: `REVENUECAT_SECRET_API_KEY`, `REVENUECAT_WEBHOOK_TOKEN`, `REVENUECAT_APP_ID`, `PREMIUM_PRODUCT_IDS=com.seensnap.premium.monthly,com.seensnap.premium.annual`. Use Secret Manager references for secret values.
- Webhook destination: `https://seensnap-api-staging-7znwtd6zta-uc.a.run.app/api/v1/billing/revenuecat`. Configure the exact `Authorization: Bearer …` value privately; test a provider event and then a real sandbox purchase. A dashboard TEST response proves reachability, not entitlement correctness.
- Restore policy: **Keep with original App User ID**; SeenSnap uses its authenticated user UUID. Do not enable transfers to unrelated accounts to work around a failed restore.
- `BETA_PREMIUM_AUTO_GRANT=false`. Enable `BILLING_ENABLED=true` only with complete configuration and controlled sandbox testing. New sales disabled must not disable refunds/restores for existing customers.
- Set `BILLING_TEST_USER_IDS` to explicit SeenSnap UUIDs for the sandbox and review accounts. This temporarily ignores their complimentary grants without deleting them; removing a founder UUID from the list restores its complimentary benefit.
- Photos: `MODERATION_IMAGE_PROVIDER=vision`, `MODERATION_IMAGE_PROJECT=seensnap-staging`; enable `vision.googleapis.com` and the runtime service account's required project service usage permissions. Use ADC; no downloaded service-account key. Verify safe selected-photo upload and outage recovery without changing an existing photo on failure.
- `AGE_ELIGIBILITY_ENFORCED=true` is mandatory for public launch, but stage activation only after native/web clients capable of showing the age screen are available. Legacy clients otherwise receive a policy error they cannot explain. No historic account should be silently marked adult.

Configuration check, from the repository in authenticated Cloud Shell:

```bash
python3 deploy/launch_status.py
python3 deploy/public_launch_check.py --expected-commit "$SEENSNAP_RELEASE"
```

The second command checks the single serving revision, fails on missing or unexpected configuration, prints no secrets/user IDs, and **always leaves `ready_for_public_release=false`** because live acceptance is outside its scope. `SEENSNAP_RELEASE` must be the reviewed final full SHA. Presence of a secret reference does not prove its content, provider access or webhook delivery.

After deploying the candidate's usage instrumentation, run `python3 deploy/ai_usage_report.py --freshness=24h`. It reports aggregate request/token/error/latency counts, distinct accounts, missing usage, truncation and shared catalog cost separately. `--per-account` emits short account hashes rather than raw UUIDs. Optional `--rates <reviewed JSON>` produces estimates from explicit current prices; absent prices mean unknown cost, not zero. Use `--logs <restricted JSON>` for offline analysis. Cloud Billing is the source for actual spend, including provider costs absent from a sampled log report. Never paste raw prompts or customer-level logs into the public release record.

## Trailer and age disclosures requiring final evidence

Both trailer implementations now use YouTube's documented privacy-enhanced `youtube-nocookie.com` iframe. Native uses an owned local HTML/WebView bridge with `https://com.seensnap.app` as the required app identity, nonpersistent storage and cookie sharing disabled. It sends no SeenSnap account or taste information. Top-level, clicked subframe and popup outbound links open in the system browser; provider media/ad subframes remain available. Web uses its current page origin. Autoplay, sound preference, fullscreen position, retry and error 153 handling are preserved.

Mobile typecheck and all **121 client tests passed**, including five detailed bridge/source tests. These execute the generated iframe/bridge and callbacks; they are not an iPhone/iPad playback capture. A **fresh native build and physical-device acceptance remain required** for autoplay, sound fallback, fullscreen/rotation, app resume, account switch, referrer identity, error recovery and external links. Existing TestFlight installs do not gain this change from a backend deploy.

The provider's official privacy-enhanced documentation plus Google-staff issue 571927087 supports a scoped Tracking=No assessment, not zero collection. Declare provider session/device identifiers, video/ad interaction and playback diagnostics as detailed in `POLICY_REVIEW_DEC16.md`; include provider IP-derived Coarse Location for contextual advertising. Advertising=Yes, while the constrained native player itself supports Unrestricted Web Access=No. Keep final public App Privacy/policy publication pending archive validation and the remaining provider settings.

The new eligibility control is over-18 self-attestation, not identity verification or Apple's Declared Age Range API. The questionnaire's age-assurance choice can describe that implemented candidate control once tested. “Social Media Disabled for Under 13” must remain No because its required platform integration is not implemented; an 18+ terms statement is not a substitute. Review actual catalog metadata, posters and trailers for content-frequency answers. Do not select None for every content category simply because adults are the intended audience, or treat the app's minimum account age as Apple's calculated content rating.

## Reviewer access: a launch gate, not a checkbox

Apple asks for usable account access, and subscription review takes place in sandbox. SeenSnap's backend deliberately ignores sandbox subscription grants for UUIDs outside `BILLING_TEST_USER_IDS`. Therefore an instruction to “create any account with Sign in with Apple” alone is insufficient for reviewing Premium.

1. Prepare dedicated, SeenSnap-controlled review identities through the existing Apple/Google sign-in path. Keep them isolated from private customer data; seed only synthetic titles/lists/team examples if needed.
2. Record their actual SeenSnap UUIDs and include the billing-review identity in the sandbox allowlist. Keep its subscription expired/Free at review start, so the reviewer can exercise the paywall and purchase rather than see complimentary Premium.
3. Rehearse sign-in from a clean iPhone without access to an employee's existing session. Ensure the provider's authentication requirements can be completed by App Review using the supplied authorized access. Do not share an employee's Apple account, disable account security to bypass a challenge, or re-enable email-only/dev sign-in.
4. Put permitted credentials/access instructions only into App Store Connect's review fields through a secure entry flow. No passwords, private keys or live one-time codes in Git/docs. If no usable supported OAuth identity can be provisioned, resolve the access method with Apple before submission; do not claim a demo mode exists.
5. Keep the account and backend available throughout review. A video or screenshot supplements, but does not replace, working access.

Suggested review notes, **fill verified details and remove this drafting label before submitting**:

> SeenSnap is an entertainment discovery and social app for adults 18+. It does not stream full films or episodes. The public storefront is initially US-only; invited international beta members use TestFlight separately. Sign in using the dedicated OAuth review access supplied in the review fields. Confirm age, complete or skip the supported taste setup, and open Discover, Swipe and My Picks. The supplied billing-review account starts Free and is enabled for Apple's sandbox transactions. Open Profile → Settings → Premium to view monthly/annual plans, buy and restore; both plans unlock the same personal-use Concierge benefits. Free accounts include three successful Concierge searches per UTC calendar month. Failed/empty searches do not use the allowance. Concierge asks for separate consent before sending the request and a limited taste summary to Google Vertex AI; permission can be withdrawn in Privacy & Visibility. Profile/team photo uploads ask for Google Cloud Vision safety review permission. Reports and blocking are available in the social controls. Account deletion is under Settings → Account; it does not cancel an Apple subscription. Terms, Privacy and Support are linked in Settings. External providers include Apple/Google authentication, Google Cloud, RevenueCat, TMDB, YouTube and Expo push. Tested build, backend SHA, device models/OS versions and any reproducible steps: [insert verified results].

Do not claim moderator review response times, complete content filtering, zero tracking or a test result that has not been demonstrated.

## Exact acceptance evidence to collect

| Area | Minimum evidence on the final candidate |
| --- | --- |
| Startup/performance | Cold open, relaunch, session expiry, Wi-Fi/cellular; Discover/Swipe/My Picks usable without freeze; warm/cold timings recorded separately; no recurring pool errors |
| Recommendations | At least 50 consecutive swipes, direct save/rate/send actions, My Next Watch sync; personal reasons still grounded; ratings saved at bottom of their equal-score bucket |
| Free allowance | Three successful independent requests; fourth paywall; failed/empty/duplicate retry does not consume a new slot; month reset display |
| Payments | Monthly + annual purchase; user cancels sheet; restore; delayed verification; renewal; cancel renewal retains paid access; expiry/refund revoke; grace/billing retry; account switch; reinstall |
| Complimentary | Precutoff founder remains lifetime after reinstall/refund; no purchase prompt; later new user remains Free; no automatic charge at beta end |
| Consent/eligibility | Missing age gate, under-18 block, signout/delete access; declined AI consent sends no personal prompt; grant/revoke/refinement/resume; core recommendations work without AI consent |
| Safety | Report post/story/message, block, local text rejection, safe photo and provider outage, inspect/remove/suspend/restore through moderation tooling; verify suspended account cannot publish |
| Privacy/deletion | Public/followers/private audiences and private Watch Teams; delete account including Apple reauthentication, purchases explained separately, no restored deleted profile |
| Layout | iPhone small screen + iPad, all ten ratings accessible, keyboard/safe areas, native swipe smoothness and trailer controls/rotation |

Known purchase-recovery limitation to record in acceptance: a deferred-approval response (RevenueCat code 20) remains pending across restarts until a purchase is positively verified. An empty restore alone cannot prove that Apple declined or expired the approval request, so it deliberately does not clear that marker. Automatic recovery after a declined/expired approval is not implemented; do not mark that scenario passed or advise another purchase without resolving the Apple transaction state. Ordinary pre-payment rejections and a network failure followed by an explicit empty store restore plus verified Free backend membership have separate tested retry paths.

Keep aggregate evidence in the release record. Redact user IDs, prompts, tokens and transaction credentials from broadly shared logs. Do not send exploitative material to test image moderation; use controlled provider fixtures for blocked verdicts and a benign real upload to validate connectivity.

## Build, beta, public activation

1. Integrate all candidate changes, pass PostgreSQL CI and release checks, record the final SHA. Confirm legal/public SDK-key build variables before building. The profile remains named `testflight` and environment `preview`; these labels alone do not prove release readiness or prevent App Store submission.
2. Deploy the exact SHA with the existing guarded rollout (backup, migration, candidate checks, exact revision traffic). Preserve concurrency 4 until measured evidence supports tuning. Record rollback revision and real SQL check results.
3. Build a fresh EAS iOS store binary from the same SHA. Existing native project settings matter; run `npm ci`, `npx --yes eas-cli@latest env:pull preview --non-interactive`, `npm run release:check`, then `npx --yes eas-cli@latest build --platform ios --profile testflight`. Record the build ID and auto-incremented build number. A backend or Netlify deployment cannot update installed JavaScript/native assets; Expo Updates is disabled.
4. The authentication fix and Build 7 now have source/static verification. Resolve the upload hold above: the existing internal group has automatic distribution enabled. Coordinate backend compatibility and tester release, or verify that Apple automation has been disabled, before running the prepared guarded local-key command for exact Build 7. Do not treat `--no-auto-testflight-setup` as a switch for existing Apple distribution settings. Existing Swedish testers can remain on TestFlight; refresh builds before expiry. Do not change their Apple storefront to work around a US-only public listing.
5. Complete the above device/sandbox acceptance. The twelve genuine native screenshots and branded layouts are uploaded and verified saved for English (US), with six images in each iPhone and iPad gallery. Final release visual approval and content-rights confirmation remain pending. Inspect the submitted archive’s aggregated native privacy report. Do not manufacture UI screens or advertise unavailable features.
6. Review temporary beta expiry from the API environment with its normal database configuration:

```bash
python -m app.scripts.finalize_beta_premium --effective-at "$SEENSNAP_LAUNCH_AT"
```

   Choose `SEENSNAP_LAUNCH_AT` as the explicitly approved public launch timestamp with timezone. The read-only output supplies a count and fingerprint. Communicate temporary access changes before applying the reviewed set. The apply form additionally requires `--apply --expected-count <reviewed count> --expected-fingerprint <reviewed fingerprint>`; do not run from this document blindly. Founder and paid grants remain unchanged, and no user is charged.
7. Activate the strict age policy with compatible clients in place; re-run public configuration checks. Verify the saved contact and screenshot sets, obtain final release visual approval, and complete reviewer access, privacy and age answers; add both first subscription products alongside the app version, then submit the complete package. Do not submit a stale Build 4 merely because it is available in TestFlight.
8. After approval and final operational readiness, manually release in the United States. Monitor purchase verification/webhook failures, API error/latency, startup failures and provider spend; retain a named responder and backend rollback plan. iOS app rollback needs a corrected build rather than an assumed instant binary revert.

## Operational moderation commands

From `apps/api` using the normal authenticated API environment, `python scripts/moderate.py queue` and `inspect --report <report UUID>` support review. `resolve --report <UUID> --action remove|suspend|dismiss --operator <work identity> --rationale <review decision>` defaults to dry-run; `--apply` records the change. The target command handles profile, post, comment, story, team, team activity, list and message. Use the CLI's actual `--help` for final syntax. No moderation action has been performed by this runbook. Assign an inbox/queue owner, daily review, urgent escalation and appeals handling before launch.

These commands need authorized SQL connectivity and the API environment. A plain Cloud Shell checkout does not have the Cloud Run database socket or secret bindings. Use an approved private operator environment with Cloud SQL connectivity, or a dedicated operator job with the reviewed serving image, identity and bindings. Do not expose a public moderation endpoint or repurpose the migration job for routine operations. `inspect` intentionally shows reported content: keep its output in restricted operator tools/logs, not this repository, broad tickets or ordinary deployment transcripts.

## Primary sources checked December 16

- [Apple App Privacy details](https://developer.apple.com/app-store/app-privacy-details/) and [Manage App Privacy](https://developer.apple.com/help/app-store-connect/manage-app-information/manage-app-privacy/): declare app and provider collection accurately; a consent screen does not itself eliminate a disclosure.
- [RevenueCat Apple privacy guidance](https://www.revenuecat.com/docs/platform-resources/apple-platform-resources/apple-app-privacy): purchase history and custom user-ID handling; purchase purposes include functionality and analytics.
- [Apple complete-review guidance](https://developer.apple.com/help/app-review/before-submitting-for-review/complete-review/): usable reviewer access and an expired subscription account for reviewing purchases.
- [First In-App Purchase submission](https://developer.apple.com/help/app-store-connect/manage-submissions-to-app-review/submit-an-in-app-purchase/): submit first subscriptions with the app version.
- [Age rating](https://developer.apple.com/help/app-store-connect/manage-app-information/set-an-app-age-rating/), [screenshots](https://developer.apple.com/help/app-store-connect/reference/app-information/screenshot-specifications/), [review guidelines](https://developer.apple.com/app-store/review/guidelines/).
