# SeenSnap — approved launch decisions and completion plan

Decision record: November 29, 2026 (America/New_York). This is a launch plan, not a claim that the integrations or account settings below have been deployed or verified.

## Approved product and pricing

- One SeenSnap Premium tier: **$4.99/month** or **$39.99/year**, with identical benefits. Recommend annual; clearly disclose the full annual charge. Its monthly equivalent is about $3.33 and the saving against 12 monthly payments is about 33%.
- Free includes personalized Swipe and For You, core SceneDNA, ratings, personal rankings, lists, Social, and Watch Teams. Recommendation quality stays equally strong for both tiers.
- Free includes **three successful Concierge searches per calendar month**. The existing server uses UTC calendar months. Show the reset date. Errors, timeouts, no-results responses, canceled/abandoned work and idempotent retries must not consume an extra allowance. Verify these behaviors at the route level, not just the entitlement helper.
- Premium includes unlimited normal personal use of Concierge, including refinements. Keep automated-use protection and operational concurrency limits in the background. Do not advertise future Watch Team Concierge, taste evolution or deeper insights as available benefits.
- No auto-renewing introductory free trial at launch. Paid monthly/annual subscriptions themselves renew normally with clear Apple disclosures.
- **Everyone currently on the platform receives lifetime complimentary Premium**, replacing the earlier 90-day proposal and the narrower active-feedback cohort. Include current Swedish users. Record a fixed eligibility cutoff and an auditable account-ID snapshot before granting; never use an ongoing rule that grants lifetime access to every future signup. No grants have been applied by this document.
- Use a separate, server-verified complimentary grant with no expiry. It must survive reinstall, login method changes linked to the same account, and purchase refunds; it must not create an Apple subscription or charge. Do not transfer it to unrelated accounts or reactivate deleted accounts. Explain the status as “Lifetime Premium — thank you for being an early SeenSnap member.”
- Turn off unrestricted beta auto-granting for public signup. Review any later beta grants separately so they do not accidentally become lifetime grants. Keep dedicated billing test accounts able to exercise Free/purchase/expiry paths without removing anyone's real lifetime benefit.
- **Initial public launch: United States, adults 18+.** Earlier 13+ planning is superseded for this launch.

## Completed according to Stefan

- Paid Apps Agreement active, bank account active, W-9 submitted October 25.
- Digital Services Act trader information verified.
- Apple Small Business Program accepted; 15% commission active.
- support@seensnap.com established.

Do not ask Stefan to repeat these steps. Check for new outstanding account notices before submission. At the reported 15% rate, $4.99 leaves about $4.24 and $39.99 about $33.99 before taxes, refunds, RevenueCat and operating costs; those figures are not profit.

## 1. Stabilize loading before asking users to buy

Engineering owns the backend and client performance fixes. The November 29 changes shorten DB transaction lifetimes around recommendation retrieval, batch My Picks previews, avoid ORM per-title reloads, retain visible Discover content, eliminate duplicate initial Trending loads, stop hidden My Picks refreshes, and stop preferences from delaying the first swipe card. Ranking quality and the candidate evidence budgets are retained.

Deploy the backend only after PostgreSQL CI passes. The rollout now checks a real SQL-backed title lookup as well as process health and route presence. Preserve the current recovery concurrency initially. Confirm live pool exhaustion does not recur; measure warm and cold requests separately before changing concurrency, instance minimums or SQL capacity.

Client changes require a fresh iOS binary and TestFlight distribution. Netlify and backend deployment alone cannot replace JavaScript bundled into the installed app. Check Discover, 50+ consecutive swipes, returning to My Picks, large lists and ratings on real iPhone/iPad, Wi-Fi and cellular. Proposed acceptance targets: warm My Picks API p95 under 1 second, warm first visible Discover/Swipe content under 2 seconds on a representative device/network, no duplicate mutation, blank-screen loop or lost queue. These are targets, not measured achievements. Measure cold personalized retrieval separately and improve remaining slow stages rather than substitute generic picks.

## 2. Create the two Apple subscription products

Engineering/Elizabeth can enter the product configuration with App Manager/Admin access. Stefan handles account-holder-only actions and final business/legal verification.

In App Store Connect → SeenSnap → Monetization → Subscriptions:

- Create **SeenSnap Premium**, one subscription group, with monthly and annual products at the same service level.
- Proposed IDs, subject to checking for existing products before creation: `com.seensnap.premium.monthly` and `com.seensnap.premium.annual`. Product IDs are permanent; retain already-created correct IDs instead of duplicating them.
- Set US prices to $4.99/month and $39.99/year. Limit initial availability to the approved US launch. No introductory trial or promotional automatic conversion.
- Add English (US) group/product names, descriptions, correct tax category, actual paywall review screenshots and reviewer notes. Use a benefit description such as “Unlimited personal-use SeenSnap Concierge searches and refinements.”
- Keep the app itself free to download. Verify both subscription products and their group are complete and ready to add to the same submission as the app version.

## 3. Finish and verify RevenueCat and server entitlements

Code already includes a native RevenueCat purchase/restore flow, server receipt synchronization, authenticated webhooks, product allowlisting, sandbox separation and server-authoritative entitlements. Live configuration and purchase lifecycle success are **not yet confirmed**.

- Connect the correct app: bundle `com.seensnap.app`, Apple app ID `6835181142`, team `7Z8CYNB749`.
- Supply RevenueCat's required **In-App Purchase key** from Apple Users and Access → Integrations → In-App Purchase, plus the issuer ID and any other credentials its dashboard requires. The earlier App Store Connect upload key does not establish this integration. Upload secrets directly to the provider/secret store, never the repo or chat.
- Map both Apple products to one RevenueCat `premium` entitlement and the current offering's monthly/annual packages. Verify credentials in RevenueCat.
- Set the iOS public SDK key in the EAS environment. Set backend secret API key, webhook authentication secret, expected RevenueCat app ID and exact approved product IDs in Secret Manager/runtime configuration. Wire the webhook to `/api/v1/billing/revenuecat` and verify receipt and replay handling.
- Keep the SeenSnap account UUID as the RevenueCat identity. Current code expects purchases to stay with the original account; align the restore/transfer policy and account-switch messaging with that behavior.
- Enable sales only after test verification. Lifetime users should see their complimentary status, not a purchase invitation. Do not infer Premium from a local client flag.
- Verify immediate access after successful Apple purchase plus backend confirmation. If confirmation is delayed, show a recoverable checking state, retain the transaction and allow Restore; do not invite a second charge.

## 4. Finish the customer-facing release build

- Present annual as Recommended and show **$39.99 billed annually**, alongside **$4.99 billed monthly**, with actual localized StoreKit prices. Do not present the annual equivalent as the amount charged today.
- Keep Restore Purchases, Manage Subscription, cancellation/renewal disclosure, Terms, Privacy, subscription terms and support reachable. Cancellation should retain access through the verified paid period; account deletion must explain that an Apple subscription is managed separately.
- Update current “Premium during beta” text for the lifetime cohort. Remove trial language, unsupported paid benefits and demo/test-account entry points from the public build; keep review access available through normal secure authentication.
- Add explicit 18+ eligibility handling to signup/onboarding and enforce it server-side, including Apple/Google sign-in paths. A repository search did not find a dedicated age-eligibility gate in the current auth/onboarding flow; confirm the full paths before implementation. Apply the policy consistently to existing accounts; do not assume a lifetime grant proves adulthood.
- Complete Apple's content questionnaire honestly for movie/trailer content, social posts, chat and user-generated content. Use the appropriate higher age override for the 18+ policy; the store rating does not replace an in-app eligibility check.
- Verify report/block/moderation flows and an operating support process for Social, stories, chat and Watch Teams. Preserve private team content and explicit publishing choices.

## 5. AI usage, model verification and economics

The repository integration is **Google Vertex AI with Gemini** (not a provider named Vortex). The previously supplied successful deployment selected `gemini-3.5-flash-lite` in `us`; the adapter fallback also names that model. Re-read the serving Cloud Run revision's provider/model/location to confirm the actual current runtime before approving cost assumptions. Do not treat a code default as proof of the live model.

Current instrumentation records request duration, outcomes, stages and retrieval counts. The inspected Vertex adapter parses the content response but does not persist `usageMetadata`; a complete per-user token/cost ledger is still needed.

- Record every actual model call, with request ID, pseudonymous account key where applicable, plan at time of call, provider/model/location, purpose, latency, outcome, retry number and provider usage metadata. Include prompt, output, cached and thinking/reasoning tokens where returned; distinguish missing usage from zero.
- Attribute intent interpretation, refinements, relevance assessment and other Concierge calls to the request. Track shared public-title style enrichment separately as recommendation infrastructure; otherwise “Concierge cost per user” will be misleading. Include failed/retried paid provider calls even though they do not consume the Free allowance.
- Compute estimated spend from a versioned, verified pricing table by model/token category. Reconcile it with Google Cloud Billing export/report totals. Per-user costs are attributed estimates; the provider invoice is the authoritative aggregate bill. Separate AI cost from Cloud Run, SQL, storage and RevenueCat charges.
- Dashboard: daily active/free/paying/lifetime users, successful Concierge searches and refinements, failure rate, p50/p95 latency, tokens and estimated cost per successful search, cost per account/month and aggregate spend. Compare paid revenue net of commission with all relevant costs. Keep lifetime-cohort costs visible.
- Configure spend/error alerts and abuse detection without a normal-use Premium monthly cap. Avoid storing raw prompts or personal lists in operational logs; document necessary personalization data sent to the provider and verify consent requirements before transmission.

## 6. Legal review, business address and Swedish testers

Stefan should review final Terms, Privacy and subscription terms before submission. Cover SceneDNA inputs and personalization, Concierge/provider data handling, public/private social content, account deletion and retention, subscriptions/renewal/refunds, complimentary lifetime access and minimum age. Verify policy text against actual data flows and store privacy disclosures. Engineering validates working links and in-app controls; business/legal approval remains with SeenSnap.

Confirm whether Lake Mary is still SeenSnap LLC's correct legal/registered address or an outdated address. Do not replace it merely because the operating office is in Miami. If the legal or trader address has changed, the Account Holder should update the relevant Apple organization/business records (and D-U-N-S where applicable) and follow Apple's verification/support process. Keep displayed contact details and policies accurate.

Keep current Swedish testers in TestFlight with continuing supported builds while the public App Store release is US-only. TestFlight and App Store distribution are separate, and builds expire after 90 days. Verify their access on the new beta build. Lifetime Premium is an account entitlement; it does not make a US-only App Store listing downloadable through a Swedish storefront or extend a TestFlight build's expiry. A later Sweden public release needs a separate availability decision and regional review; don't ask users to change their Apple region.

## 7. Test purchases and submit

Use dedicated sandbox billing accounts without complimentary grants masking the result. Normal lifetime users keep their benefits. Verify monthly and annual purchase; immediate entitlement; cancellation of the purchase sheet; delayed confirmation; Restore; renewal; auto-renewal cancellation with continued paid-period access; expiry; refund/revocation; grace period/billing retry; duplicate/out-of-order webhooks; account switching; reinstall; and offline recovery. TestFlight transactions are sandbox transactions, not real charges. Record the app build, backend commit and evidence for each case.

Also verify the fourth successful Free search reaches the paywall, failed/empty/canceled requests release their reservations, retrying one request cannot double-consume, and lifetime accounts remain uncapped. Confirm free and paid accounts use the same recommendation scoring and quality.

Prepare final iPhone/iPad screenshots from the release build, descriptions/keywords, gold app icon, support/privacy URLs, accurate App Privacy disclosures and SDK privacy manifests, export compliance answers, 18+ rating and US availability. Supply review notes and secure reviewer access describing the Free, paid and lifetime paths. Submit the first subscriptions and their group with the new app version. Select manual release so approval does not publish the app before the team is ready.

Release only after functional/device acceptance, performance evidence, successful subscription lifecycle testing, reviewed policies and Apple approval. TestFlight availability alone is not a public launch approval.

## Immediate ownership

| Owner | Next action |
|---|---|
| Engineering | Finish performance verification and deployment; verify runtime provider; implement lifetime cutoff/grants, age eligibility and AI cost ledger; complete RevenueCat configuration and release build. |
| Elizabeth / App Store operator | Configure the approved subscription group/products, coordinate sandbox testing, populate store metadata and prepare submission. Engineering supplies IDs, screenshots and technical review notes. |
| Stefan | Confirm the correct legal/trader address, provide any missing RevenueCat/account-holder access, and approve final policies. Commercial agreement/banking/tax/Small Business enrollment need no repeat work unless Apple flags a change. |
| Team | Test the release candidate on iPhone/iPad, including Swedish TestFlight access; confirm purchase and speed acceptance before manual public release. |

## Primary references

- Apple subscription submission: https://developer.apple.com/help/app-store-connect/manage-submissions-to-app-review/submit-an-in-app-purchase
- Apple age ratings: https://developer.apple.com/help/app-store-connect/manage-app-information/set-an-app-age-rating
- Apple availability: https://developer.apple.com/help/app-store-connect/manage-your-apps-availability/manage-availability-for-your-app-on-the-app-store
- Apple TestFlight: https://developer.apple.com/help/app-store-connect/test-a-beta-version/testflight-overview/
- Apple trader information: https://developer.apple.com/help/app-store-connect/manage-compliance-information/manage-european-union-digital-services-act-trader-requirements/
- RevenueCat Apple purchase credentials: https://www.revenuecat.com/docs/service-credentials/itunesconnect-app-specific-shared-secret/in-app-purchase-key-configuration
- RevenueCat product/entitlement setup: https://www.revenuecat.com/docs/projects/configuring-products
