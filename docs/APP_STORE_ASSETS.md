# SeenSnap App Store assets

Prepared December 16, 2026. **Capture plan and design draft; no native screenshots or upload-ready store artwork were produced by this document.** Existing repository images are branding/content assets, not verified captures of the release candidate. RevenueCat work remains separate.

## Deliverables and dimensions

Produce six English (US) portrait screenshots for iPhone, plus six separately captured/recomposed iPad screenshots. Apple currently requires at least one Dynamic Island medium-display iPhone screenshot and one 13-inch iPad screenshot for this universal app; it accepts up to ten per device size. Use opaque PNG or JPEG, without an alpha channel. Match the actual App Store Connect slot before upload. [Apple specifications](https://developer.apple.com/help/app-store-connect/reference/app-information/screenshot-specifications/)

| Store slot | Accepted portrait pixels | Accepted landscape pixels | Working master |
| --- | --- | --- | --- |
| iPhone — Dynamic Island, medium | 1179 × 2556 or 1206 × 2622 | 2556 × 1179 or 2622 × 1206 | 1206 × 2622 |
| iPad — 13-inch | 2064 × 2752 or 2048 × 2732 | 2752 × 2064 or 2732 × 2048 | 2064 × 2752 |
| iPhone — Dynamic Island, large, optional additional set | 1260 × 2736, 1290 × 2796 or 1320 × 2868 | Corresponding reversed dimensions | Use the device actually captured |

Capture the app at the native device resolution first. The final composition canvas uses a supported size; do not stretch a phone capture into an iPad layout. Keep the UI's aspect ratio and readable scale. Recheck Apple's page if upload is delayed or the slot changes.

## Six-screen narrative and copy

The first three images should communicate discovery, personal taste and Concierge at a glance. Show one meaningful UI state per image. The text below is artwork copy outside the real capture; it must not be painted into the app UI.

| Order / filename stem | Headline | Supporting line | Actual screen to capture |
| --- | --- | --- | --- |
| 01-discover | **Your next great watch.** | Explore films and series worth a closer look. | Discover with actual browsing content and navigation visible. The current native capture shows Trending; its caption does not claim that those titles are personalized. |
| 02-swipe | **A better way to find your next watch.** | Browse picks. Save what catches your eye. | Swipe with a fully loaded title and real “Why it’s here.” Capture at rest. The current fixture truthfully says “Limited match data”; keep that visible and do not invent a match percentage or stronger taste evidence. |
| 03-concierge | **Start with your mood.** | Tell Concierge what you’re in the mood to watch. | The genuine Discover Concierge starting screen, with its composer and available actions. The isolated capture environment has no AI provider: do not show fabricated results or refinements. A future result-based frame requires a real successful request on the intended release. |
| 04-scenedna | **Your taste. Your SceneDNA.** | See the signals behind your recommendations. | SceneDNA overview populated from the capture account's real ratings/saves/swipes. Include the identity summary and signal evidence; no invented percentage or futuristic DNA dashboard. |
| 05-picks | **Keep the good ones close.** | Save, rate and organize films and series. | My Picks / My Next Watch populated with saved titles; use the actual list or ranking view if that explains the benefit more clearly at thumbnail size. |
| 06-teams | **Find your next watch together.** | Share picks with your Watch Teams. | A real private demonstration Watch Team with authorized test members, shared titles and a meaningful discussion or picks view. Do not expose customer messages or imply joint streaming. |

The current Concierge frame makes no paid-benefit, price or successful-result claim. It shows the actual starting screen and invites a mood-based request. Add allowance/Premium claims only after the deployed allowance and purchase access are verified and the captured screen supports the promise. Do not imply a completed AI search in a landing-screen image.

**Candidate correction, pending build/device verification:** the source's misleading PREMIUM badge on Discover's SceneDNA shortcut and deeper-insights upsell have been removed, and core SceneDNA access is available to Free users. Unlimited Concierge remains the paid launch differentiator. Capture the new candidate once built; an older TestFlight screenshot may still show the obsolete upsell. Do not retouch an old badge out of a screenshot or conceal it with a frame. Future insights should not be advertised before their implemented behavior is tested.

## Visual direction grounded in the app

- Use the shipped camera/play mark from `apps/mobile/assets/branding/seensnap-mark-gold.png` or `seensnap-logo-gold.png`. The approved app icon is `app-icon.png`. Do not redraw the mark, use an unrelated “S.” badge, or substitute generated lettering.
- Base canvas `#080B0E`, elevated surface `#0E1317`, white `#F6F6F2`, secondary text `#B8BEC3`, accent `#FFE600` from `src/constants/theme.ts`. The metallic gold logo is an existing asset; surrounding UI accents remain the app's brighter yellow.
- Use Instrument Sans Semibold/Bold for headlines and Instrument Sans Regular for supporting text. The app reserves Bodoni Moda for editorial moments; do not turn every frame into a serif advertisement. IBM Plex Mono can label a small section number.
- A large logo can anchor image 01 above/alongside the app capture. Keep the UI dominant. Later frames use a smaller consistent mark. A generated navy/gold spotlight background is decorative only, placed behind real captures; it must not depict nonexistent features.
- Maintain generous margins, two-line maximum headlines and restrained gold rules. No neon gradient overload, giant fake percentages, star ratings, unearned awards, “#1” claims or imaginary testimonials. Keep all screenshots appropriate for a general store audience, even though account eligibility is 18+.
- iPad artwork must show the iPad layout. Use its width for a larger real capture and shorter copy; don't merely center a tiny phone inside a tablet canvas. Check every caption at App Store thumbnail scale.

`app-store-assets/composition.html` is a local layout and export tool with six blank, clearly labeled capture slots. It uses the actual brand mark, local Instrument Sans fonts and the generated `assets/app-store/artwork/scenedna-background.png` as a decorative background. It does not simulate the app. The separate `brand-hero-concept.png` is marketing concept art, not a screenshot substitute.

Run `python3 -m http.server 8765 --bind 127.0.0.1` from `docs/app-store-assets` (or the unzipped standalone bundle) and open `http://localhost:8765/composition.html`. The exact logo, fonts, font license and decorative artwork are bundled; no npm install is needed. Choose iPhone or iPad, select the six original captures, and review the local previews. The tool accepts only the corresponding portrait device resolutions, keeps each device set separate, and does not upload files. Exports remain disabled until real captures and brand/fonts are loaded and the operator confirms release/content review. Draft previews always carry a watermark; validated export creates exact-size opaque RGB PNGs without that draft watermark. This is artwork preparation, not an automated rights check or App Store approval. Inspect exported files before upload.

The reproducible automated route is documented in `RENDER_NATIVE_CAPTURES.md` inside the portable artwork kit. It records source commit, Debug simulator configuration, actual device/runtime and hashes. Its six frames are populated from genuine native UI with controlled fixture data; the Concierge frame remains a starting screen. The generated manifest explicitly leaves public-upload review pending.

## Capture checklist

1. Install the exact intended release candidate on a real iPhone and iPad, or capture the actual native simulator build produced from that candidate. Record commit, build number, device, OS, capture date and account/cohort type in a private capture log. A browser rendering is not evidence of the native layout.
2. For release-device captures, use a dedicated controlled account through supported sign-in and confirm age/consent normally. The automated simulator route instead uses the existing Debug-only local sign-in against a disposable loopback API and fictitious adult account; record this distinction. Its seed calls the actual ratings, saves, Watch Team and taste services. Do not hardcode response JSON, scores or recommendations into the UI, grant consent for customers, or enable a production authentication bypass.
3. Wait for data and images to finish loading. Confirm no error banners, stale prices, empty rails, debug controls, keyboard covering results, personal notifications, passwords, email addresses or private customer material. Capture actual UI without retouching away defects.
4. Retain untouched full-resolution originals. Use consistent orientation and appearance. Preserve safe areas and controls. Never upscale a messaging-app thumbnail or use the old TestFlight build to represent new behavior.
5. Audit artwork rights for posters, stills, logos, avatars and any trailer material. Access via TMDB/YouTube does not by itself establish advertising-use rights. Use cleared content and record the basis. Avoid graphic/sexual imagery, profanity and unrelated external-provider branding as the focus.
6. Produce the two native device sets, then add the approved surrounding copy/background. Export opaque RGB/sRGB PNGs at the chosen supported dimensions; visually inspect text, UI and alpha removal. Suggested names: `en-US_iphone_01-discover.png` through `06-teams`, and equivalent `en-US_ipad_*` files.
7. Keep original captures and final artwork distinct. Before upload, confirm the six images match the selected App Store build and current benefits. Review the upload previews for scaling and order. No placeholder, draft watermark or blank capture slot may be submitted.

For subscription review screenshots, capture the **actual working paywall** showing localized Apple products, billing period, restore/manage actions and links. This is a separate review asset, not a substitute for the six marketing screenshots. Do not claim it is ready before products load and the purchase flow is tested.

## Optional video preview

A preview video is **optional** and must not delay the screenshot submission. If made, use a 20–25-second sequence of real native footage: Discover (0–4s), a smooth Swipe/save (4–8s), Concierge request/refinement (8–14s), My Picks (14–18s), Watch Team (18–22s), brief brand/end frame (22–25s). Use simple cuts/dissolves; avoid fabricated gestures, fake loading speed or transitions implying unavailable features. Design for muted autoplay and disclose sign-in/Premium requirements. Do not include specific prices or unlicensed trailer/music clips. [Apple preview guidance](https://developer.apple.com/app-store/app-previews/)

Accepted preview exports differ from screenshot pixels: iPhone portrait **886 × 1920**, iPad 13-inch portrait **1200 × 1600**; reverse for landscape. Apple's limits are 15–30 seconds, 500 MB, maximum 30 fps; H.264 `.mov`, `.m4v` or `.mp4` is supported. Use the current [preview specifications](https://developer.apple.com/help/app-store-connect/reference/app-information/app-preview-specifications/) when encoding. A generated brand animation may complement genuine app footage but cannot replace it.

## Status

Prepared: six-image narrative, landing-accurate Concierge copy, brand references, exact target sizes, layout, and automated native capture/composition workflow. Native capture execution, rendered output inspection, release equivalence, rights verification and App Store upload must each be recorded separately. The presence of this plan or workflow does not represent a completed capture or approved marketing asset.
