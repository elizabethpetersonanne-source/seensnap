# App Store age-rating source review

Reviewed December 16, 2026 against candidate `9c1cd579f86d6395df0b69ed7c10d1dbb5af807a` and the subsequent catalog safety patch described below. This is a conservative proposed questionnaire, not a claim that every catalog video has been watched or that metadata proves content safety. The approved minimum account age is 18; use Apple's higher-rating override if the calculated rating is lower.

## Proposed content frequencies

SeenSnap exposes a broad, repeatedly browsable movie/TV catalog, including genre filtering and trailers. It has no child-safe certification ceiling. The following **Frequent** proposals classify available catalog breadth conservatively; they do not represent measured impressions or claim every title contains the material.

| Questionnaire subject | Proposed answer | Basis and limits |
| --- | --- | --- |
| Profanity / crude humor | Frequent | Adult comedy, crime and drama remain eligible; no profanity classification is applied to third-party videos or catalog text. |
| Horror / fear | Frequent | Users may repeatedly browse the horror/thriller catalog; no fear-content restriction exists. |
| Alcohol / tobacco / drug references | Frequent | Broad mature movie/TV coverage has no exclusion for these themes or depictions. |
| Mature / suggestive themes | Frequent | Crime, war, trauma and mature relationship stories remain discoverable. |
| Non-graphic sexual content / nudity | Frequent | This category also covers romantic intimacy and suggestive dialogue; romance and mature drama are available without a content-frequency ceiling. This is not a claim of observed explicit imagery. |
| Cartoon / fantasy violence | Frequent | Animation, fantasy and adventure are not restricted to nonviolent titles. |
| Realistic violence | Frequent | Action, crime, thriller and war browsing have no violence restriction. |
| Guns / weapons | Frequent | Those same catalog areas remain available without a weapons-content restriction. |
| Graphic sexual content / nudity | Intended None; visual confirmation outstanding | Adult flags and official-video labels are not proof that all images/clips meet this category's exclusion. Do not certify a completed review from source alone. |
| Prolonged graphic / sadistic violence | Intended None; visual confirmation outstanding | Horror/thriller availability and the absence of video-level classification prevent a source-only guarantee. An 18+ override does not make an Unrated result publishable. |

The exact display may use older "Frequent or Intense" labels. Select the corresponding frequency; do not manufacture examples or claim this note is a full catalog inspection.

## App features are distinct from film subject matter

- User-generated content, Social Media, Messaging/Chat: **Yes**.
- Advertising: **Yes** for embedded YouTube's potential ad presentation; privacy-enhanced embedding is not an ad-free guarantee.
- Dating/Relationships: **No**. Taste matching connects entertainment interests, not romantic partners or a romantic AI companion.
- Medical/Treatment information: **None**; Health/Wellness recommendations: **No**. Recommending a medical drama does not provide medical guidance.
- Real-money gambling, simulated gambling, contests and loot boxes: **No/None**. Personal movie rankings and Watch Team voting are not wagering or competitive prizes. A film about a casino does not introduce a betting feature.
- Shared Location and Parental Controls: **No**. Country selection for catalog availability is not live location sharing or a parental-control feature.
- Social Media Disabled for Under 13: **No**. Apple's definition requires its Declared Age Range API integration, which this implementation does not have.
- Age Assurance: **Yes only for the tested, enforced self-declaration flow**; accurately describe it as self-declaration, not government-ID verification.
- Unrestricted Web Access: **No for this candidate's owned player**: no address bar/general browser; top-level external HTTP(S) navigation opens the external browser, while provider subframes remain available. Confirm this on the device build being submitted.

## Source evidence

- `apps/api/app/services/discovery_feed.py`: `catalog_page` requests `include_adult=false`; `eligible` rejects metadata flagged `adult`. `_video` selects only official YouTube **Teaser/Trailer**, preferring a teaser.
- `apps/api/app/services/tmdb.py`: `list_tmdb_genres` exposes the combined movie/TV genre list; catalog requests do not impose a certification ceiling. The subsequent safety patch limits `fetch_title_videos` to explicitly official YouTube **Trailer/Teaser** records with nonempty keys, including the title-card endpoint. It excludes Featurette, Clip and unofficial entries.
- The safety patch excludes explicit TMDB `adult=true` catalog records on ingestion, Discover collections, cached collection/Swipe replays, For You pools, related caches and title detail/media routes. Cached partial data cannot clear a later positive flag. Existing user ratings/lists are not deleted. Missing flags remain unknown; this is not a content classifier or an age-certification ceiling.
- No inspected trailer selector enforces a rating certification, red-band exclusion or per-video graphic-content classification. TMDB's `include_adult` parameter is separate from its certification filters.

## Remaining bounded review

Before certifying the two graphic-content answers, inspect representative actual posters/gallery images and videos from adult-oriented horror, crime, war and relationship titles through both Swipe/Preview and title cards. Record the title, returned YouTube key, surface and finding privately. If prohibited explicit or prolonged graphic material is reachable, remove/restrict that content rather than changing an answer merely to obtain 18+. Official metadata identifies a source preference; it does not establish distribution rights or replace content review.

## Verification run record

At this review's status check for the exact candidate above:

- [Verify SeenSnap, run 49964069378](https://github.com/elizabethpetersonanne-source/seensnap/actions/runs/49964069378): completed successfully, including API tests/PostgreSQL migrations, mobile/web verification and deployment-safety tests.
- [Capture real native App Store screens, run 49964069589](https://github.com/elizabethpetersonanne-source/seensnap/actions/runs/49964069589): native Simulator build was running after dependency installation, isolated database setup and local API/Metro startup. Screenshots had not yet been captured. These historical statuses are not completion claims; read the live run before using its artifacts.

## Primary references

- [Apple age-rating definitions](https://developer.apple.com/help/app-store-connect/reference/app-information/age-ratings-values-and-definitions/)
- [Apple rating setup and higher-age override](https://developer.apple.com/help/app-store-connect/manage-app-information/set-an-app-age-rating/)
- [TMDB movie discovery filters](https://developer.themoviedb.org/reference/discover-movie)
- [TMDB video metadata endpoint](https://developer.themoviedb.org/reference/movie-videos)
