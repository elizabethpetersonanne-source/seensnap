# Isolated native screenshot fixture

This fixture runs the **current app and its real API** against a disposable local
database. Alex Morgan, Jordan Lee, Sam Rivera, their ratings, lists, posts and
Friday Film Club are fictional examples. No customer accounts, customer data,
customer tokens, live AI credentials or purchase credentials are used.

## Provenance and boundaries

`catalog.json` contains real movie/series titles, years, genres, cast metadata and
poster/backdrop URLs read from SeenSnap's unauthenticated public catalog API.
Every selected title records its source URL and retrieval time; its returned
TMDB identity and exact title were checked. The separate trending snapshot is a
public source snapshot at its recorded time. It is not a current popularity
claim beyond that snapshot. Poster artwork remains the original catalog asset.

The loopback provider serves a finite **unpersonalized candidate corpus** to the
ordinary discovery service. The service computes exclusions, SceneDNA scores,
reasons and ordering from this fictional account's actions. No personalized
response, percentage or reason is hardcoded. Candidate eligibility in this
capture is a test fixture, **not evidence of real-time streaming availability**.
There are no fabricated service badges, subscription offers, trailers, keyword
tags, related-title edges or theater listings. Availability fields retained in
the source snapshot are not used to infer rental versus subscription status.

The Concierge screen is captured in its genuine landing state, showing real
account-derived context/prompts where available. No AI search result is
fabricated. No provider key is available and no query should be submitted.

These screenshots demonstrate actual UI with example data. They do not verify
production performance, live purchases, external integrations or real customer
recommendation quality. Capture manifests and review notes must retain this
distinction. Never ship the fixture provider or accounts to a public environment.

## Run on an isolated runner

Create an empty PostgreSQL database and user `seensnap_capture`, with PostgreSQL
bound only to `127.0.0.1:55432`. Do not expose trust authentication to a network.
From `apps/api`, use these environment values:

```sh
export ENVIRONMENT=local
export SEENSNAP_CAPTURE_FIXTURE=1
export DATABASE_URL=postgresql+psycopg://seensnap_capture@127.0.0.1:55432/seensnap_capture
export TMDB_API_KEY=local-capture-only
export TMDB_BASE_URL=http://127.0.0.1:8001/3
export DISCOVERY_STYLE_ENRICHMENT=false
export CONCIERGE_AI_PROVIDER=
export CONCIERGE_AI_API_KEY=
export GCP_PROJECT_ID=
export GCS_BUCKET_NAME=
export GOOGLE_APPLICATION_CREDENTIALS=
export AGE_ELIGIBILITY_ENFORCED=true
```

1. Run `python -m alembic upgrade head` against that empty database.
2. Start the metadata provider: `python -m uvicorn scripts.native_capture.provider:app --host 127.0.0.1 --port 8001`.
3. Wait for `http://127.0.0.1:8001/health`.
4. Run `python scripts/seed_native_capture.py`. The seeder refuses any existing
   users/catalog. Recreate the disposable database after an interrupted seed;
   it never deletes customer-shaped data or silently resets an existing DB.
5. Start the real API: `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`.
6. Build a Debug native app with `EXPO_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1`
   and `EXPO_PUBLIC_ENABLE_DEV_AUTH=true`. Sign in through the normal development
   login as `screenshot@capture.seensnap.invalid`. This login remains unavailable
   in the release app; no auth bypass is added to production.

Seeded UI anchors: My Picks has Little Miss Sunshine rated 10, seven other ranked
titles, four Next Watch titles and the public list Friday night favorites. Watch
Teams includes Friday Film Club with three members and ranked picks Knives Out,
The Grand Budapest Hotel and The Holdovers. The profile and SceneDNA are generated
from the same actual domain records as the other screens.

The native workflow must fail if title content/poster images do not load, retain
the original simulator screenshots, and disclose the fixed example account.
Allow public image.tmdb.org assets on the capture runner. Do not copy live
customer photos or contacts into these fixtures.
