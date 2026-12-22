"""Loopback-only, read-only PUBLIC CATALOG fixture for native UI captures.

This never returns app recommendations or match percentages. The real API does
all eligibility, account filtering, ranking, explanations and continuation.
Discovery candidates exercise that code; they are not a claim of current
subscription availability. No provider badges, fake trailers, or invented
related-title edges are returned. See README.md for the capture limitations.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request

from scripts.seed_native_capture import catalog_metadata, validate_target

validate_target(dict(os.environ))
if os.environ.get("TMDB_BASE_URL") != "http://127.0.0.1:8001/3":
    raise RuntimeError("Capture provider requires its exact loopback URL.")

catalog = json.loads(Path(__file__).with_name("catalog.json").read_text())
app = FastAPI(title="Synthetic capture public-catalog fixture", docs_url=None, redoc_url=None)
GENRES = {"Action": 28, "Adventure": 12, "Animation": 16, "Comedy": 35,
          "Crime": 80, "Documentary": 99, "Drama": 18, "Family": 10751,
          "Fantasy": 14, "History": 36, "Horror": 27, "Music": 10402,
          "Mystery": 9648, "Romance": 10749, "Science Fiction": 878,
          "TV Movie": 10770, "Thriller": 53, "War": 10752, "Western": 37,
          "Action & Adventure": 10759, "Kids": 10762, "News": 10763,
          "Reality": 10764, "Sci-Fi & Fantasy": 10765, "Soap": 10766,
          "Talk": 10767, "War & Politics": 10768}


@app.middleware("http")
async def loopback_only(request: Request, call_next):
    if request.client and request.client.host not in {"127.0.0.1", "::1", "testclient"}:
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail": "Local capture only"}, status_code=403)
    return await call_next(request)


def raw_title(row):
    kind = "movie" if row["content_type"] == "movie" else "tv"
    metadata = catalog_metadata({**row, "source_url": row.get("source_url", catalog.get("trending_snapshot", {}).get("source_url", "")),
                                 "retrieved_at": row.get("retrieved_at", catalog.get("trending_snapshot", {}).get("retrieved_at", ""))})
    return {**metadata, "id": row["tmdb_id"], "media_type": kind,
        "title" if kind == "movie" else "name": row["title"],
        "original_title" if kind == "movie" else "original_name": row.get("original_title") or row["title"],
        "release_date" if kind == "movie" else "first_air_date": row["release_date"],
        "overview": row["overview"], "poster_path": "/" + urlparse(row["poster_url"]).path.rsplit("/", 1)[-1],
        "backdrop_path": "/" + urlparse(row["backdrop_url"]).path.rsplit("/", 1)[-1] if row.get("backdrop_url") else None,
        "genres": [{"id": GENRES[g], "name": g} for g in row["genres"] if g in GENRES],
        "genre_ids": [GENRES[g] for g in row["genres"] if g in GENRES],
        "runtime": row.get("runtime_minutes"), "number_of_seasons": row.get("season_count"),
        "vote_average": row.get("tmdb_rating"), "original_language": row.get("language"),
        "_capture_candidate_fixture": True}


def page(rows, page_number):
    # Stable finite source; never claim popular order or synthesize more pages.
    return {"page": page_number, "total_pages": 1, "total_results": len(rows),
            "results": rows if page_number == 1 else []}


@app.get("/health")
def health():
    return {"capture": "localhost-only", "customer_data": False}


@app.get("/3/genre/{kind}/list")
def genres(kind: str):
    return {"genres": [{"id": ident, "name": name} for name, ident in GENRES.items()]}


@app.get("/3/discover/{kind}")
def discover(kind: str, request: Request):
    params = request.query_params
    rows = [raw_title(t) for t in catalog["titles"] if ("movie" if t["content_type"] == "movie" else "tv") == kind]
    date_key = "primary_release_date" if kind == "movie" else "first_air_date"
    release_key = "release_date" if kind == "movie" else "first_air_date"
    for bound, op in (("gte", lambda a, b: a >= b), ("lte", lambda a, b: a <= b)):
        value = params.get(date_key + "." + bound)
        if value:
            rows = [r for r in rows if r.get(release_key) and op(r[release_key], value)]
    wanted = params.get("with_genres")
    if wanted:
        ids = {int(value) for value in wanted.replace("|", ",").split(",") if value.isdigit()}
        rows = [r for r in rows if ids.intersection(r["genre_ids"])]
    if params.get("with_people") or params.get("with_cast"):
        wanted = params.get("with_people") or params["with_cast"]
        ids = {int(value) for value in wanted.replace("|", ",").split(",") if value.isdigit()}
        rows = [r for r in rows if ids.intersection({p["id"] for p in r["credits"]["cast"]})]
    # We have no verified keyword/crew-ID corpus. Empty is truthful.
    if params.get("with_keywords") or params.get("with_crew"):
        rows = []
    return page(rows, int(params.get("page", 1)))


@app.get("/3/trending/{kind}/week")
def trending(kind: str, page: int = 1):
    rows = [raw_title(t) for t in catalog.get("trending_snapshot", {}).get("titles", [])
            if t.get("poster_url") and (kind == "all" or ("movie" if t["content_type"] == "movie" else "tv") == kind)]
    return globals()["page"](rows, page)


@app.get("/3/movie/now_playing")
def now_playing(page: int = 1):
    # No captured theatrical source; do not label arbitrary catalog as current.
    return globals()["page"]([], page)


@app.get("/3/{kind}/{title_id}/{extra:path}")
def supplementary(kind: str, title_id: int, extra: str):
    if extra == "watch/providers":
        return {"id": title_id, "results": {}}
    if extra in {"recommendations", "similar"}:
        return page([], 1)
    if extra == "images":
        return {"id": title_id, "backdrops": [], "posters": []}
    return {"id": title_id, "results": []}


@app.get("/3/{kind}/{title_id}")
def detail(kind: str, title_id: int):
    for row in [*catalog["titles"], *catalog.get("trending_snapshot", {}).get("titles", [])]:
        if row["tmdb_id"] == title_id and ("movie" if row["content_type"] == "movie" else "tv") == kind:
            return raw_title(row)
    raise HTTPException(404, detail="Title was not included in the public capture snapshot")
