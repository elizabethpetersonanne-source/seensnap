# SeenSnap policy and App Privacy review packet

Prepared December 16, 2026. **Engineering draft for Stefan's review, not an approved legal policy.** It describes candidate release behavior; do not publish statements about controls before those controls ship and are tested. No change to the public website or Apple privacy answers is made by this file.

## Verified public pages and concrete corrections

On December 16, certificate-validated HTTP requests returned genuine policy/help content at `https://seensnap.app/privacy/`, `/terms/`, `/subscription-terms/`, and `/support/`. Each policy identifies effective November 22, 2026, version 3.0. `/privacy-policy/` returned 404 and must not be used in App Store metadata.

The current Privacy Policy already describes ratings, rankings, preferences, SceneDNA inferences, social/messages, selected images, requests sent to external AI, RevenueCat, Expo push, account-linked first-party analytics, retained request history and deletion limitations. It distinguishes the static marketing site from third-party media in the app. Keep this distinction: a website with no analytics pixels does not mean the native app collects no data.

The current Subscription Terms speak generally about offers and temporary beta access. They do not promise the approved founder lifetime entitlement or spell out the launch allowance. The current Terms say the app is only for US residents, conflicting with the approved continuing Swedish TestFlight cohort. All pages show the Miami office address; validate its legal/contact use separately from App Store Connect's registered business/trader address.

## Proposed text deltas for review

These paragraphs are replacement/addition candidates, not promises that supersede existing contracts automatically. Stefan should approve final effective date, exact scope of lifetime access, retention wording and international beta treatment.

### Privacy — Concierge permission and provider

> SeenSnap Concierge uses Google Vertex AI, including Gemini models. Before your first Concierge request, we ask for permission to send your search and follow-up messages and a limited summary of relevant SeenSnap taste information to that service. The summary may include selected rated, ranked, saved, liked and disliked titles, SceneDNA signals, your selected region and streaming-service preferences. We do not add your account name, email address, private messages or social posts to that request. Information you type into a prompt is sent as part of that prompt, so do not include sensitive or confidential information. You can decline and keep using Swipe, For You and other core features. You can withdraw permission in Settings → Privacy & Visibility. Withdrawal stops future personal-data AI requests; it cannot recall a request already sent. Request history and provider retention are subject to the retention provisions and provider arrangements described in this policy.

Confirm that a provider/model change requiring materially different disclosures forces a fresh consent. Do not claim zero retention, no model training, US-only processing, or immediate erasure at Google without checking the actual contractual configuration and provider terms. Consent does not substitute for those checks.

### Privacy — selected-photo safety checks

> When you choose a profile or Watch Team photo, SeenSnap asks for permission to send that selected image to Google Cloud Vision for an automated safety check. We remove image metadata before this check. The check helps identify sexual or graphic content; it is not an identity-verification or face-recognition feature. Only the photo selected for upload is sent, not your full photo library. If you decline or the check cannot complete, we do not replace your current photo. Automated checks can make mistakes; contact support@seensnap.com if you need help.

Do not apply this statement to bug-report attachments unless the final implementation actually sends them through Vision. Current candidate safety checks cover profile/team images; private text screening is local and does not send chat content to Vertex or Vision.

### Terms and subscription terms — launch offer

> SeenSnap's free membership includes personalized discovery, SceneDNA matching, ratings and rankings, lists, Social and Watch Teams, and three successful personal Concierge searches per UTC calendar month. The app displays the allowance and reset date. Technical failures and searches returning no results do not consume a successful-search allowance; retrying the same request does not consume it twice. Premium includes unlimited ordinary personal-use Concierge searches and follow-up refinements. Both monthly and annual Premium provide the same benefits. Free recommendation quality is not intentionally reduced to encourage a purchase.

> At US launch, Premium is offered at $4.99 billed monthly or $39.99 billed annually upfront, plus applicable taxes as shown by Apple. The annual equivalent is approximately $3.33 per month, but the annual amount is charged upfront. Actual purchase and renewal terms are shown in the App Store purchase flow. There is no auto-renewing introductory free trial at launch. A purchase requires a separate affirmative action; using the free allowance or complimentary access does not authorize billing.

> Premium subscriptions renew unless canceled under the applicable Apple terms. Canceling renewal ordinarily preserves access through the verified paid period. Use Restore Purchases for eligible purchases associated with the same SeenSnap account and Apple Account; use Manage Subscription for Apple's cancellation controls. Deleting the app or your SeenSnap account does not itself cancel an Apple subscription. Apple handles refund requests under its rules and applicable law.

Keep the existing fair-use clause against automation, scraping, abuse and resale. Do not turn “unlimited personal use” into an undisclosed ordinary-use monthly cap. Incident protection and short request concurrency limits should not be marketed as an allowance.

### Complimentary lifetime access

> SeenSnap grants complimentary lifetime Premium to the eligible early-member cohort recorded for the November 29, 2026 approval. Eligible accounts show “Lifetime Premium” in the app and are not charged for that grant. It is an account benefit, not an Apple subscription, and does not automatically convert into one. Reinstalling or signing back into the same account does not remove the grant. Later temporary beta access is separate and can end on the communicated date; it never starts a charge automatically.

Before publishing, define “lifetime” in a way consistent with the promise (for example, duration of the account while SeenSnap offers the service) and applicable rights; do not add a discretionary right to revoke ordinary promised access merely for commercial convenience. Explain account deletion, policy enforcement, non-transferability, service discontinuation and whether later Premium feature changes are included. Obtain Stefan's decision for those terms rather than silently narrowing the user promise. Record the immutable cohort cutoff and audit trail internally, not a list of member emails on the website.

### Eligibility and invited international beta

> The initial public App Store release is offered in the United States to adults 18 and older. Separately invited adult beta participants may continue using SeenSnap through TestFlight in the countries where their invitation and Apple's service are available. A TestFlight invitation or complimentary membership does not make the public app available in a different storefront and does not extend the expiry of a beta build. Mandatory rights that apply to a beta participant in their location are not waived.

Confirm that this exception accurately covers current Swedish testers. Do not broaden public storefront availability or ask people to change their Apple region. The age screen records an over-18 declaration, policy version and confirmation time; it does not collect a full date of birth or verify identity documents. Avoid claiming government-ID or biometric age verification.

### Safety, support and retention

Describe the available report/block controls, local text checks, selected-photo safety service and human review/appeal process. Do not promise all content is screened successfully, continuous monitoring, a guaranteed decision or an emergency service. Assign a real support/queue owner and escalation procedure before launch.

Confirm the deletion explanation against the final route and new tables. Age/AI-consent rows should be removed on account deletion; retained moderation/support/purchase records require justified purpose and appropriate access restrictions. Keep deletion-of-account and cancellation-of-Apple-subscription separate. Do not claim that removing a user foreign key anonymizes any free-text diagnostics or screenshot.

## App Privacy answers — source-grounded draft

Select **“Yes, we collect data from this app.”** This matrix is a proposed starting point for the final binary and live provider settings. “Linked” is Yes when the app can associate the record with the SeenSnap UUID, even if a provider receives only that UUID. Optional uploads and opt-in Concierge are still collection categories when offered. Avoid declaring merely hypothetical data that a user could type into an unrestricted text box.

Purpose abbreviations below: **Functionality**, **Personalization**, **Analytics**, **Third-Party Advertising**. These correspond to Apple's named choices. The embedded YouTube player may serve nonpersonalized advertisements, so the relevant provider data needs an advertising purpose even though SeenSnap has no standalone advertising SDK. **The new privacy-enhanced trailer implementation and provider evidence support a scoped Tracking=No assessment; final publication remains pending release-archive validation and the remaining provider-configuration checks below.**

| Apple data type | Proposed selection / linked status | Purposes grounded in this app | Concrete source and qualification |
| --- | --- | --- | --- |
| Name | Collect; linked Yes | Functionality | OAuth display name and editable profile display name: `models/user.py`, `services/auth.py`, `/me` |
| Email Address | Collect; linked Yes | Functionality | User/auth identity, support and sign-in; RevenueCat is not sent email via custom attributes in the inspected client |
| Contacts | Collect; linked Yes | Functionality, Personalization | In-app social graph: follows, conversation/team participants and taste-based people discovery; this does **not** mean address-book access |
| Photos or Videos | Collect photos; linked Yes | Functionality | Profile/team MediaAssets and selected bug-report screenshots; Cloud Vision on profile/team uploads. No camera roll bulk collection or user video upload established |
| Emails or Text Messages | Collect; linked Yes | Functionality | Stored direct/team conversations (`models/messaging.py`); no external AI processing of private messages in this release |
| Customer Support | Collect; linked Yes | Functionality | Stored bug-report description, optional diagnostics/screenshots, reporter ID; support correspondence |
| Other User Content | Collect; linked Yes | Functionality, Personalization | Posts, comments, stories, reviews, list names/items, bios, ratings/rankings and user-entered Concierge requests. Add Analytics only for specific content actually analyzed for that purpose |
| Search History | Collect; linked Yes | Functionality, Personalization | Persisted Concierge original/current intents and refinement turns in `models/entitlements.py`; this alone establishes collection even if ordinary magnifying-glass query text is not retained |
| User ID | Collect; linked Yes | Functionality, Personalization, Analytics | Account UUID, username, auth identity; RevenueCat `configure({appUserID:userId})`; analytics events linked to account |
| Device ID | Collect; linked Yes | Functionality, Analytics, Third-Party Advertising | Account-linked device/push record plus the trailer provider's session/device identifiers for security and aggregate measurement. No IDFA collection established; a temporary identifier is not automatically anonymous |
| Purchase History | Collect; linked Yes | Functionality, Analytics | Apple/RevenueCat product, transaction, renewal/refund/expiry and subscription status; RevenueCat dashboard use. UUID can be linked to email in SeenSnap |
| Product Interaction | Collect; linked Yes | Functionality, Personalization, Analytics, Third-Party Advertising | First-party swipe/save/view/feature events plus provider video/ad interactions used for playback, security and aggregate measurement. Personalization here describes SeenSnap taste recommendations, not personalized YouTube advertising |
| Advertising Data | Collect; linked Yes | Analytics, Third-Party Advertising | Embedded-provider impressions/clicks and measurement; no SeenSnap account/taste payload is attached to the player. Treat pre-aggregation session linkage conservatively, not as anonymous device-side aggregation |
| Coarse Location | Collect; linked Yes | Third-Party Advertising | Provider IP-derived general area can inform nonpersonalized ads. Google explicitly documents this for embedded-service information and contextual ads. This is not precise GPS or a full-location permission, and is distinct from the selected catalog market |
| Performance Data | Collect; linked Yes | Functionality, Analytics | Server timing, account-linked trailer readiness/stalls and provider playback performance. Aggregated route statistics alone are not account linked; the combined category must cover the linked paths too |
| Other Diagnostic Data | Collect; linked Yes | Functionality, Analytics | First-party platform/build/session/errors plus provider playback errors and security telemetry; source `analytics.ts`, `trailer-diagnostics.ts`, `models/analytics.py` and provider documentation |
| Other Data Types | Collect; linked Yes | Functionality; Personalization for preference/inference portions | Age-policy attestation, AI consent version/time, entitlement/cohort status, selected market/services and derived SceneDNA profile; distinguish these uses rather than call an age declaration a taste signal |

**Do not select on current first-party evidence alone:** payment-card/bank details (Apple handles these); phone/physical address of app users; precise GPS location; health/fitness; biometric/sensitive identity data; microphone/audio recordings; environment/body scanning; gameplay content. A corporate App Review contact phone is not user app collection. No full date of birth is collected by the age implementation. Free-form text can contain personal details without meaning the product explicitly solicits every possible category.

**Resolve before final publish:**

- **Country vs location:** select Coarse Location for the documented provider contextual-ad use of IP-derived general area; do not infer precise GPS collection from this or the selected two-letter catalog market. Google's partner-sites policy expressly includes YouTube embeds and IP/general-location processing; My Ad Center explains that nonpersonalized Google/YouTube ads can use current location. Treat the combined provider category as linked via IP/session. Confirm no additional location use is introduced by the final archive or production integrations.
- **YouTube/embedded media:** both players now create `youtube-nocookie.com` privacy-enhanced iframes. The native bridge supplies bundled HTML, `https://com.seensnap.app` identity, nonpersistent WebView storage and disabled cookie sharing; it routes external top-level, clicked subframe and popup destinations to the system browser. Provider subframes/ads remain operational. Implementation and source tests are complete; actual iPhone/iPad playback/referrer and outbound-navigation validation still gate publication. This change requires a fresh native build; it does not alter existing TestFlight installs.
- **Attribution/affiliate links:** an AffiliateClick model and catalog affiliate fields exist, but this alone is not evidence that cross-company advertising attribution is active. Inspect production destinations/integrations. Label advertising or tracking only when it is actually present; do not invent an “ad-free” promise.
- **Crash data:** no Sentry/Firebase/third-party crash SDK appears in the inspected JS package list. Check the final native archive and any crash-report collection enabled through services before selecting or omitting Crash Data. Apple-collected data alone is not automatically SeenSnap collection; distinguish reports SeenSnap actually collects.
- **Provider settings:** RevenueCat custom-ID and purchases are established. No client `collectDeviceIdentifiers`, `setEmail`, `setDisplayName` or marketing attributes were found in the inspected purchase integration. Dashboard integrations could add processing not visible in source; verify them. Check Expo, Google sign-in, WebViews and native manifests for the final archive.

Recommended broad response pending these checks: **data is linked to the user** for the established account-backed categories. Do not call it anonymized because IDs are UUIDs. Complete per-type purposes; do not blanket-apply Analytics or Advertising to every record. The App Privacy form, website policy and in-app consent each serve different purposes and all must remain accurate.

## Focused SDK, trailer and affiliate audit

These findings are from source and installed dependency inspection on December 16, not a packet capture of an App Store archive.

| Surface | Confirmed data path | Conclusion and exact remaining check |
| --- | --- | --- |
| First-party analytics | `src/lib/analytics.ts` posts event name, properties, platform, app build, random session ID and timestamp to SeenSnap `/events`; authenticated API links the account UUID. `models/analytics.py` stores these fields. Trailer diagnostics send state/attempt; watch handoff events include title, provider and account identity. | Functionality/analytics and taste personalization are established; these events are not anonymous. No advertising relay is called in this implementation. Verify live log exports and any separately configured integrations. |
| RevenueCat | `purchases.native.ts` uses authenticated SeenSnap UUID, offerings, purchase/restore and receipt-based status. No customer email/display-name attributes, `collectDeviceIdentifiers`, marketing attributes or advertising SDK integration calls found. | User ID and Purchase History, linked Yes; purchase Functionality and Analytics. RevenueCat's own guide says its purchase handling does not inherently track for advertising. Verify dashboard integrations before final per-type tracking answers; source cannot see those settings. |
| Native YouTube wrapper | `native-youtube-embed.tsx` uses the OS WebView and owned `youtube-embed.ts` local HTML with a privacy-enhanced iframe; no maintainer-host URL, SeenSnap user ID, taste summary or auth token is sent to the player. Native origin/referrer is the registered bundle ID. | Nonpersistent storage and disabled cookie sharing isolate the player from ordinary browsing. Public links open externally; player/ad subframes are not blocked. Confirm actual playback, iframe domain/referrer and navigation on the final iPhone/iPad archive. |
| Web trailer | `youtube-player.tsx` initializes the documented API around an existing privacy-enhanced iframe, with page origin and `strict-origin-when-cross-origin` referrer policy. | Player survives resize/mute and retains autoplay/retry behavior. Browser storage follows the browser's policy; do not claim the native nonpersistent-storage setting applies to the website. |
| Watch destinations / affiliates | `watch_options.py` returns stored provider destinations. `services/tmdb.py` constructs provider search URLs using title query; no advertising/user identifier appended. Native UI launches provider app or browser and separately records a first-party watch handoff. `AffiliateClick` and `affiliate_partner` exist, but no production writer/affiliate-tag attachment was found. | No established affiliate tracking implementation from these models alone. Inspect live stored destination URLs, redirect chains and external account integrations for identifiers/affiliate tags. A normal external-provider visit is not proof SeenSnap links data for ad measurement. |

Google's supported privacy-enhanced mode limits use of embedded viewing for personalization and serves nonpersonalized advertisements when ads appear. Both candidate players now enable it. The required app identity/referrer is retained; no advertising controls, logos, links or media requests are intentionally blocked.

The official YouTube issue **571927087**, especially the Google-staff reply **#11 (November 4, 2026)**, clarifies that IP addresses, temporary identifiers and playback/ad/diagnostic events reach Google before aggregation. Session-level association remains possible, but the described isolated embed data is not joined with third-party data for conversion attribution or cross-site advertising measurement. This is provider evidence, not a SeenSnap packet capture or a Google ruling on Apple's labels. Applying Apple's definition supports **Tracking=No for this implementation**, while Device ID, Product Interaction, Advertising Data and diagnostics remain collection categories with conservative linked status. Do not infer zero collection from the domain name or nonpersistent storage.

**Validation completed:** mobile typecheck and all 121 client tests passed after the privacy-enhanced change. Five focused source tests execute the actual generated HTML/bridge and web callbacks, covering the embed host, app/page identity, autoplay/muted recovery, sound changes without reload, fullscreen position restore, inactive teardown, account remount, external navigation and error 153/retry. These do not establish physical-device/network performance.

**Remaining release gate:** build the final archive and verify iPhone/iPad visible-trailer autoplay, muted fallback, fullscreen/rotation, app resume/account switch, error recovery and external YouTube/advertiser links. Confirm ordinary browsing does not remain inside the player, required referrer identity reaches YouTube, and the final SDK/privacy report matches the reviewed integration. Keep App Privacy and website-policy publication pending this release validation and other provider settings. A single packet capture cannot replace provider processing evidence, and source tests cannot certify the installed binary.

**Age questionnaire:** Advertising=Yes because the provider may serve ads. The native player has no general browsing/address surface and routes outbound pages externally; this player supports Unrestricted Web Access=No. Validate the app's other surfaces independently. Neither answer determines whether the app tracks users.

No advertising SDK or ATT usage-description/prompt was found in the inspected client/native configuration. This observation is an audit input, not approval to track without permission. The final archive's privacy manifests and SDK inventory remain the authoritative build-specific check.

## Sign-off packet

Stefan should receive the final rendered pages/diff, founder definition, international beta exception, actual model/provider and image-check disclosure, final Apple privacy answers and a tested deletion flow. Confirm the Miami address can be used for notices and separately resolve any Apple legal-entity mismatch. Record approval without storing private credentials in the repository. Then publish the approved effective-date version, verify all in-app/store links, and capture screenshots from the actual release candidate.

## Sources

This matrix is primarily derived from repository models, routes and client call sites cited above. Provider requirements and Apple terminology were checked against:

- https://developer.apple.com/app-store/app-privacy-details/
- https://developer.apple.com/help/app-store-connect/manage-app-information/manage-app-privacy/
- https://developer.apple.com/support/user-privacy-and-data-use/
- https://www.revenuecat.com/docs/platform-resources/apple-platform-resources/apple-app-privacy
- https://developer.apple.com/app-store/review/guidelines/
- https://developers.google.com/youtube/terms/required-minimum-functionality
- https://support.google.com/youtube/answer/171780?expand=PrivacyEnhancedMode&hl=en
- https://support.google.com/youtube/answer/132596?hl=en
- https://issuetracker.google.com/issues/571927087 (Google-staff technical replies; search-index content inspected where direct rendering required sign-in)
- https://policies.google.com/technologies/partner-sites
- https://support.google.com/My-Ad-Center-Help/answer/12155656?hl=en
- https://developers.google.com/youtube/iframe_api_reference#Examples

Apple treats private in-app messages as message data and requires provider/WebView collection to be accounted for. RevenueCat's guidance calls for Purchase History and the custom User ID used here, with purchase Functionality and Analytics purposes; account-linked IDs make these linked data. These source rules do not prove that all production provider settings have been audited.
