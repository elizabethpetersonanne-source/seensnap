from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from urllib.parse import quote
from typing import Any
from time import monotonic

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.concierge_runtime import timeout_for
from app.services.catalog_policy import is_adult_title
from app.models.content import ContentAvailability, ContentTitle

TMDB_IMAGE_BASE_URL = "https://image.tmdb.org/t/p/w500"
TMDB_BACKDROP_IMAGE_BASE_URL = "https://image.tmdb.org/t/p/w780"
SUPPORTED_PROVIDER_ALIASES = {
    "netflix": ("netflix", "Netflix"),
    "amazon prime video": ("prime_video", "Prime Video"),
    "prime video": ("prime_video", "Prime Video"),
    "apple tv plus": ("apple_tv_plus", "Apple TV+"),
    "appletv+": ("apple_tv_plus", "Apple TV+"),
    "apple tv+": ("apple_tv_plus", "Apple TV+"),
    "max": ("hbo_max", "HBO Max"),
    "hbo max": ("hbo_max", "HBO Max"),
    "disney plus": ("disney_plus", "Disney+"),
    "disney+": ("disney_plus", "Disney+"),
    "hulu": ("hulu", "Hulu"),
    "paramount plus": ("paramount_plus", "Paramount+"),
    "paramount+": ("paramount_plus", "Paramount+"),
    "amazon prime": ("prime_video", "Prime Video"),
    "prime": ("prime_video", "Prime Video"),
    "peacock premium": ("peacock", "Peacock"),
    "peacock": ("peacock", "Peacock"),
}
PROVIDER_LINK_TEMPLATES = {
    # Subscription streamers
    "netflix": {"app_url": None, "web_url": "https://www.netflix.com/search?q={query}"},
    "prime_video": {"app_url": None, "web_url": "https://www.amazon.com/s?k={query}&i=instant-video"},
    "amazon_prime_video": {"app_url": None, "web_url": "https://www.amazon.com/s?k={query}&i=instant-video"},
    "apple_tv_plus": {"app_url": None, "web_url": "https://tv.apple.com/search?term={query}"},
    "apple_tv": {"app_url": None, "web_url": "https://tv.apple.com/search?term={query}"},
    "hbo_max": {"app_url": None, "web_url": "https://play.max.com/search?q={query}"},
    "max": {"app_url": None, "web_url": "https://play.max.com/search?q={query}"},
    "disney_plus": {"app_url": None, "web_url": "https://www.disneyplus.com/search?q={query}"},
    "hulu": {"app_url": None, "web_url": "https://www.hulu.com/search?q={query}"},
    "paramount_plus": {"app_url": None, "web_url": "https://www.paramountplus.com/search/?query={query}"},
    "peacock": {"app_url": None, "web_url": "https://www.peacocktv.com/search?q={query}"},
    "peacock_premium": {"app_url": None, "web_url": "https://www.peacocktv.com/search?q={query}"},
    "starz": {"app_url": None, "web_url": "https://www.starz.com/us/en/search?q={query}"},
    "showtime": {"app_url": None, "web_url": "https://www.paramountplus.com/showtime/search/?query={query}"},
    "amc_plus": {"app_url": None, "web_url": "https://www.amcplus.com/search?q={query}"},
    "britbox": {"app_url": None, "web_url": "https://www.britbox.com/us/search/?q={query}"},
    "shudder": {"app_url": None, "web_url": "https://www.shudder.com/search?q={query}"},
    "criterion_channel": {"app_url": None, "web_url": "https://www.criterionchannel.com/search?q={query}"},
    "mubi": {"app_url": None, "web_url": "https://mubi.com/search?query={query}"},
    "crunchyroll": {"app_url": None, "web_url": "https://www.crunchyroll.com/search?q={query}"},
    # Rent / buy / transactional
    "amazon_video": {"app_url": None, "web_url": "https://www.amazon.com/s?k={query}&i=instant-video"},
    "youtube": {"app_url": None, "web_url": "https://www.youtube.com/results?search_query={query}+movie"},
    "youtube_movies": {"app_url": None, "web_url": "https://www.youtube.com/results?search_query={query}+movie"},
    "youtube_premium": {"app_url": None, "web_url": "https://www.youtube.com/results?search_query={query}"},
    "google_play_movies": {"app_url": None, "web_url": "https://play.google.com/store/search?q={query}&c=movies"},
    "microsoft_store": {"app_url": None, "web_url": "https://www.microsoft.com/en-us/search?q={query}"},
    "apple_tv_store": {"app_url": None, "web_url": "https://tv.apple.com/search?term={query}"},
    "fandango_at_home": {"app_url": None, "web_url": "https://athome.fandango.com/search?q={query}"},
    "vudu": {"app_url": None, "web_url": "https://athome.fandango.com/search?q={query}"},
    "spectrum_on_demand": {"app_url": None, "web_url": "https://ondemand.spectrum.net/search/{query}"},
    # Free / ad-supported
    "tubi": {"app_url": None, "web_url": "https://tubitv.com/search/{query}"},
    "pluto_tv": {"app_url": None, "web_url": "https://pluto.tv/en/search?query={query}"},
    "the_roku_channel": {"app_url": None, "web_url": "https://therokuchannel.roku.com/search?q={query}"},
    "freevee": {"app_url": None, "web_url": "https://www.amazon.com/s?k={query}&i=instant-video&rh=n:2858778011"},
    "kanopy": {"app_url": None, "web_url": "https://www.kanopy.com/en/search/{query}"},
    "hoopla": {"app_url": None, "web_url": "https://www.hoopladigital.com/search?q={query}&scope=everything"},
}


class TmdbConfigurationError(Exception):
    pass


def _tmdb_headers() -> dict[str, str]:
    if not settings.tmdb_api_key:
        raise TmdbConfigurationError("TMDB_API_KEY is not configured")
    return {
        "Authorization": f"Bearer {settings.tmdb_api_key}",
        "Accept": "application/json",
    }


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _poster_url(path: str | None) -> str | None:
    if not path:
        return None
    return f"{TMDB_IMAGE_BASE_URL}{path}"


def _backdrop_url(path: str | None) -> str | None:
    if not path:
        return None
    return f"{TMDB_BACKDROP_IMAGE_BASE_URL}{path}"


def _normalize_type(media_type: str | None) -> str | None:
    if media_type == "movie":
        return "movie"
    if media_type in {"tv", "series", "show"}:
        return "series"
    return None


def build_provider_destination(service_id: str, title_name: str) -> tuple[str | None, str | None]:
    template = PROVIDER_LINK_TEMPLATES.get(service_id)
    if template is None:
        return None, None
    query = quote(title_name.strip())
    app_template = template.get("app_url")
    web_template = template.get("web_url")
    app_url = app_template.format(query=query) if isinstance(app_template, str) and app_template else None
    web_url = web_template.format(query=query) if isinstance(web_template, str) and web_template else None
    return app_url, web_url


def _upsert_title_from_tmdb_result(
    db: Session, item: dict[str, Any], *, complete: bool = False,
) -> ContentTitle | None:
    """Merge partial search/discover data without erasing hydrated details.

    Only a detail response is authoritative for empty fields. Provenance is
    kept in metadata_raw so existing records can be repaired without a schema
    migration. The full-detail timestamp never advances on a search result.
    """
    media_type = _normalize_type(item.get("media_type") or item.get("content_type"))
    if media_type is None:
        return None

    tmdb_id = item.get("id")
    if not isinstance(tmdb_id, int) or isinstance(tmdb_id, bool) or tmdb_id <= 0:
        return None
    # Oct-18 brief §3 fix 6: identity is (content_type, tmdb_id).
    # Looking up by tmdb_id alone is ambiguous — a movie id can
    # overlap a TV series id.
    title = db.scalar(
        select(ContentTitle).where(
            ContentTitle.tmdb_id == tmdb_id,
            ContentTitle.content_type == media_type,
        )
    )
    if item.get("adult") is True:
        # Preserve a newly learned exclusion on existing records so cached
        # collections cannot return them. Do not create adult catalog entries.
        if title is not None:
            title.metadata_raw = {**(title.metadata_raw or {}), "adult": True}
            title.updated_at = datetime.now(timezone.utc)
            db.flush()
        return None
    if is_adult_title(title) and not (complete and item.get("adult") is False):
        # Cached/partial search data must not undo a later safety flag. Only
        # an explicit fresh detail response can correct the classification.
        return None
    if title is None:
        title = ContentTitle(tmdb_id=tmdb_id, content_type=media_type, title="Untitled", genres=[])
        db.add(title)
    normalized = dict(item)
    if "genres" not in normalized and isinstance(item.get("genre_ids"), list):
        try:
            mapping = _fetch_genre_map("movie" if media_type == "movie" else "tv")
        except (httpx.HTTPError, TmdbConfigurationError):
            mapping = {}
        normalized["genres"] = [
            {"id": gid, "name": mapping[gid]} for gid in item["genre_ids"] if gid in mapping
        ]
    fields = {
        "title": normalized.get("title") or normalized.get("name"),
        "original_title": normalized.get("original_title") or normalized.get("original_name"),
        "overview": normalized.get("overview"),
        "poster_url": _poster_url(normalized.get("poster_path")),
        "backdrop_url": _backdrop_url(normalized.get("backdrop_path")),
        "release_date": _parse_date(normalized.get("release_date") or normalized.get("first_air_date")),
        "runtime_minutes": normalized.get("runtime") if media_type == "movie" else None,
        "season_count": normalized.get("number_of_seasons"),
    }
    for key, value in fields.items():
        if value is not None and value != "":
            setattr(title, key, value)
        elif complete and key != "title":
            setattr(title, key, None)
    if normalized.get("vote_average") is not None:
        title.tmdb_vote_average = Decimal(str(round(normalized["vote_average"], 1)))
    genres = [g["name"] for g in normalized.get("genres", []) if isinstance(g, dict) and g.get("name")]
    if genres or complete:
        title.genres = genres
    previous = dict(title.metadata_raw or {})
    # Missing keys are never deletions, even in a detail response: appended
    # credits/keywords may not have been requested by a different caller.
    previous.update({k: v for k, v in normalized.items() if complete or v not in (None, "", [], {})})
    stamp = datetime.now(timezone.utc).isoformat()
    previous["_seensnap_last_ingested_at"] = stamp
    if complete:
        previous["_seensnap_details_at"] = stamp
    title.metadata_raw = previous
    title.updated_at = datetime.now(timezone.utc)
    db.flush()
    return title


def search_titles(db: Session, query: str) -> list[ContentTitle]:
    with httpx.Client(base_url=settings.tmdb_base_url, headers=_tmdb_headers(), timeout=timeout_for(15)) as client:
        response = client.get("/search/multi", params={"query": query, "include_adult": "false", "language": "en-US"})
        response.raise_for_status()

    items: list[ContentTitle] = []
    for item in response.json().get("results", []):
        media_type = _normalize_type(item.get("media_type"))
        if media_type is None:
            continue
        hydrated = _upsert_title_from_tmdb_result(db, item)
        if hydrated is not None:
            items.append(hydrated)

    db.commit()
    return items


def _pick_language_neutral_backdrop(images_response: dict[str, Any]) -> str | None:
    """Choose a TMDB backdrop with no embedded typography.

    TMDB's `/images` endpoint returns each backdrop with an `iso_639_1` field.
    A null value = language-neutral = the image contains no text overlay.
    English-tagged (or any language-tagged) backdrops usually feature the
    movie's title / campaign line painted onto the image, which competes with
    our own headline (root cause of the "Aftersun with embedded typography"
    audit defect).

    Preference order:
      1. Highest-voted language-neutral backdrop
      2. Highest-voted English backdrop (fallback — better than nothing)
      3. None — caller falls back to the default backdrop_path
    """
    backdrops = images_response.get("backdrops") or []
    if not isinstance(backdrops, list):
        return None
    language_neutral = [
        b for b in backdrops
        if isinstance(b, dict) and b.get("iso_639_1") is None and b.get("file_path")
    ]
    if language_neutral:
        # Sort by vote_average / vote_count so we pick the objectively best one.
        best = max(language_neutral, key=lambda b: (
            float(b.get("vote_average", 0)),
            int(b.get("vote_count", 0)),
        ))
        return best.get("file_path")
    english = [
        b for b in backdrops
        if isinstance(b, dict) and b.get("iso_639_1") == "en" and b.get("file_path")
    ]
    if english:
        best = max(english, key=lambda b: float(b.get("vote_average", 0)))
        return best.get("file_path")
    return None


def _fresh_stamp(value, hours=24):
    try:
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return timedelta(0) <= datetime.now(timezone.utc) - stamp < timedelta(hours=hours)
    except (ValueError, TypeError):
        return False


def refresh_title_details(db: Session, title: ContentTitle, *, timeout_seconds: float = 15) -> ContentTitle:
    if _fresh_stamp((title.metadata_raw or {}).get("_seensnap_details_at")):
        return title
    endpoint = f"/movie/{title.tmdb_id}" if title.content_type == "movie" else f"/tv/{title.tmdb_id}"
    with httpx.Client(base_url=settings.tmdb_base_url, headers=_tmdb_headers(), timeout=timeout_for(timeout_seconds)) as client:
        response = client.get(
            endpoint,
            params={"language": "en-US", "append_to_response": "credits,images,keywords", "include_image_language": "en,null"},
        )
        response.raise_for_status()
    item = response.json()

    # Prefer a language-neutral backdrop over the default one. This avoids picking
    # backdrops with embedded title typography that would compete with our headers.
    images = item.get("images") if isinstance(item.get("images"), dict) else None
    if images:
        safe_backdrop = _pick_language_neutral_backdrop(images)
        if safe_backdrop:
            item["backdrop_path"] = safe_backdrop

    # TMDB detail endpoints omit media_type; inject from our stored content_type so upsert doesn't bail
    item.setdefault("media_type", "movie" if title.content_type == "movie" else "tv")
    refreshed = _upsert_title_from_tmdb_result(db, item, complete=True)
    db.commit()
    return refreshed or title


def refresh_streaming_options(db: Session, title: ContentTitle, region: str = "US") -> list[ContentAvailability]:
    endpoint = (
        f"/movie/{title.tmdb_id}/watch/providers"
        if title.content_type == "movie"
        else f"/tv/{title.tmdb_id}/watch/providers"
    )
    with httpx.Client(base_url=settings.tmdb_base_url, headers=_tmdb_headers(), timeout=timeout_for(15)) as client:
        response = client.get(endpoint)
        response.raise_for_status()

    region_results = response.json().get("results", {}).get(region, {})

    # Delete existing rows for this title+region
    existing = db.scalars(
        select(ContentAvailability).where(
            ContentAvailability.content_title_id == title.id,
            ContentAvailability.region_code == region,
        )
    ).all()
    for row in existing:
        db.delete(row)
    db.flush()

    expires = datetime.now(timezone.utc) + timedelta(hours=24)
    created: list[ContentAvailability] = []
    seen: set[tuple[int, str]] = set()  # (tmdb_provider_id, monetization_type)

    for mono_type in ("flatrate", "free", "ads", "rent", "buy"):
        for provider in region_results.get(mono_type, []):
            tmdb_pid = provider.get("provider_id")
            if not isinstance(tmdb_pid, int):
                continue
            key = (tmdb_pid, mono_type)
            if key in seen:
                continue
            seen.add(key)

            provider_name = provider.get("provider_name") or "Unknown"
            logo_path = provider.get("logo_path")

            # Try to map to our canonical code; fall back to slugified name
            normalized = SUPPORTED_PROVIDER_ALIASES.get(str(provider_name).strip().lower())
            if normalized:
                provider_code, canonical_name = normalized
            else:
                provider_code = provider_name.lower().replace(" ", "_").replace("+", "_plus")[:64]
                canonical_name = provider_name

            app_url, web_url = build_provider_destination(provider_code, title.title)
            # Per spec: never fall back to a TMDB URL for consumer CTAs. If we don't have a
            # provider-specific search/direct link, leave web_url null so the watch-options
            # route can suppress the action rather than pointing users to TMDB.

            row = ContentAvailability(
                content_title_id=title.id,
                provider_code=provider_code,
                provider_name=canonical_name,
                region_code=region,
                monetization_type=mono_type,
                tmdb_provider_id=tmdb_pid,
                logo_path=logo_path,
                deeplink_url=app_url,
                web_url=web_url,
                is_connected_priority=False,
                expires_at=expires,
            )
            db.add(row)
            created.append(row)

    db.commit()
    return created


def fetch_title_videos(title: ContentTitle, *, client: "httpx.Client | None" = None) -> list[dict[str, str]]:
    """Fetch official YouTube trailers/teasers for a title from
    TMDB. Pass a shared `client` when calling in a loop so you reuse
    the connection pool — otherwise we build a one-shot client."""
    if is_adult_title(title):
        return []
    endpoint = f"/movie/{title.tmdb_id}/videos" if title.content_type == "movie" else f"/tv/{title.tmdb_id}/videos"
    if client is None:
        with httpx.Client(base_url=settings.tmdb_base_url, headers=_tmdb_headers(), timeout=timeout_for(10)) as c:
            response = c.get(endpoint, params={"language": "en-US"})
            response.raise_for_status()
    else:
        response = client.get(endpoint, params={"language": "en-US"})
        response.raise_for_status()
    results = response.json().get("results", [])
    videos: list[dict[str, str]] = []
    for item in results:
        if item.get("site") != "YouTube" or item.get("official") is not True:
            continue
        video_type = item.get("type", "")
        key = item.get("key")
        if video_type not in {"Trailer", "Teaser"} or not isinstance(key, str) or not key.strip():
            continue
        videos.append({
            "key": key.strip(),
            "site": "YouTube",
            "type": video_type,
            "name": item.get("name", ""),
            "official": str(item.get("official", False)),
        })
    videos.sort(key=lambda v: 0 if v["type"] == "Trailer" else 1)
    return videos


def fetch_title_gallery(title: ContentTitle, limit: int = 12) -> list[dict[str, Any]]:
    if is_adult_title(title):
        return []
    meta = title.metadata_raw or {}
    data = meta.get("images") if _fresh_stamp(meta.get("_seensnap_details_at")) else None
    if not isinstance(data, dict):
        endpoint = f"/movie/{title.tmdb_id}/images" if title.content_type == "movie" else f"/tv/{title.tmdb_id}/images"
        with httpx.Client(base_url=settings.tmdb_base_url, headers=_tmdb_headers(), timeout=timeout_for(8)) as client:
            response = client.get(endpoint)
            response.raise_for_status()
        data = response.json()
    gallery: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for item in data.get("backdrops", []):
        url = _backdrop_url(item.get("file_path"))
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        gallery.append(
            {
                "url": url,
                "kind": "backdrop",
                "width": item.get("width"),
                "height": item.get("height"),
            }
        )
        if len(gallery) >= limit:
            return gallery

    for item in data.get("posters", []):
        url = _poster_url(item.get("file_path"))
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        gallery.append(
            {
                "url": url,
                "kind": "poster",
                "width": item.get("width"),
                "height": item.get("height"),
            }
        )
        if len(gallery) >= limit:
            return gallery

    return gallery


def fetch_related_titles(db: Session, title: ContentTitle, limit: int = 10) -> list[ContentTitle]:
    from uuid import UUID
    if is_adult_title(title):
        return []
    cache = (title.metadata_raw or {}).get("_seensnap_related", {})
    if isinstance(cache, dict) and _fresh_stamp(cache.get("at"), hours=6):
        try:
            ids = [UUID(key) for key in cache["ids"]]
            by_id = {row.id: row for row in db.scalars(select(ContentTitle).where(ContentTitle.id.in_(ids))).all()}
            return [by_id[key] for key in ids if key in by_id and not is_adult_title(by_id[key])][:limit]
        except (ValueError, TypeError, KeyError):
            pass
    endpoint_root = "movie" if title.content_type == "movie" else "tv"
    with httpx.Client(base_url=settings.tmdb_base_url, headers=_tmdb_headers(), timeout=timeout_for(5)) as client:
        rec_response = client.get(
            f"/{endpoint_root}/{title.tmdb_id}/recommendations",
            params={"language": "en-US", "page": 1},
        )
        rec_response.raise_for_status()
        sim_response = client.get(
            f"/{endpoint_root}/{title.tmdb_id}/similar",
            params={"language": "en-US", "page": 1},
        )
        sim_response.raise_for_status()

    hydrated: list[ContentTitle] = []
    seen_tmdb_ids: set[int] = set()
    for item in [*rec_response.json().get("results", []), *sim_response.json().get("results", [])]:
        tmdb_id = item.get("id")
        if not isinstance(tmdb_id, int) or tmdb_id in seen_tmdb_ids:
            continue
        seen_tmdb_ids.add(tmdb_id)
        item["media_type"] = "movie" if endpoint_root == "movie" else "tv"
        row = _upsert_title_from_tmdb_result(db, item)
        if row is not None:
            hydrated.append(row)
        if len(hydrated) >= 40:
            break

    title.metadata_raw = {**(title.metadata_raw or {}), "_seensnap_related": {
        "at": datetime.now(timezone.utc).isoformat(), "ids": [str(row.id) for row in hydrated],
    }}
    db.commit()
    return hydrated[:limit]


def fetch_trending_titles(db: Session, limit: int = 20) -> list[ContentTitle]:
    hydrated: list[ContentTitle] = []
    with httpx.Client(base_url=settings.tmdb_base_url, headers=_tmdb_headers(), timeout=timeout_for(15)) as client:
        for page in range(1, 4):  # up to 3 pages = up to 60 trending items
            if len(hydrated) >= limit:
                break
            response = client.get("/trending/all/week", params={"language": "en-US", "page": page})
            response.raise_for_status()
            results = response.json().get("results", [])
            if not results:
                break
            for item in results:
                row = _upsert_title_from_tmdb_result(db, item)
                if row is not None:
                    hydrated.append(row)
                if len(hydrated) >= limit:
                    break
    db.commit()
    return hydrated


def fetch_now_playing_titles(db: Session, limit: int = 20, region: str = "US") -> list[ContentTitle]:
    """TMDB `movie/now_playing` — movies currently in theaters for the
    user's region. Discover brief: movie-only, no implied showtimes."""
    hydrated: list[ContentTitle] = []
    with httpx.Client(base_url=settings.tmdb_base_url, headers=_tmdb_headers(), timeout=timeout_for(15)) as client:
        for page in range(1, 3):
            if len(hydrated) >= limit:
                break
            response = client.get(
                "/movie/now_playing",
                params={"language": "en-US", "page": page, "region": region},
            )
            response.raise_for_status()
            results = response.json().get("results", [])
            if not results:
                break
            for item in results:
                # TMDB movie/now_playing items don't carry media_type;
                # inject it so _upsert_title treats them as movies.
                item = {**item, "media_type": "movie"}
                row = _upsert_title_from_tmdb_result(db, item)
                if row is not None:
                    hydrated.append(row)
                if len(hydrated) >= limit:
                    break
    db.commit()
    return hydrated


def fetch_popular_titles(
    db: Session,
    *,
    limit: int = 40,
    start_page: int = 1,
    exclude_title_ids: set | None = None,
    max_pages: int = 8,
    media_type_filter: str | None = None,
    genre_filter: str | None = None,
    timeout_seconds: float = 15,
    release_connection: bool = False,
) -> list[ContentTitle]:
    """Fetch popular movies + TV shows across multiple TMDB pages. Used
    as the deep cold-start pool so a brand-new user with no personalized
    signals can keep swiping past the ~60-item trending list without
    hitting empty state.

    If exclude_title_ids is provided, items whose ContentTitle.id is in
    the set are skipped BEFORE counting toward `limit` — so the caller
    is guaranteed `limit` fresh items even when previously-shown titles
    dominate the raw TMDB response. Fetches up to `max_pages` × 2 (movie
    + tv) pages, breaking early when the fresh-item quota is met.

    start_page rotates so consecutive calls return fresh titles instead
    of the same slice — callers should pass a value that shifts per
    request (e.g. based on how many titles the user has already swiped
    through this session).

    TMDB /popular endpoints support pages 1-500, so this is effectively
    unbounded for internal-alpha needs.
    """
    hydrated: list[ContentTitle] = []
    seen_tmdb_ids: set[tuple[str, int]] = set()
    exclude_set = exclude_title_ids or set()
    wanted_genre_lower = genre_filter.strip().lower() if genre_filter else None
    from app.db.read_phases import finish_read_phase
    # Oct-18 brief §4: respect media type at the TMDB endpoint level.
    # If a type filter is set we only hit the corresponding /popular
    # endpoint rather than fetching both and silently mixing.
    if media_type_filter == "movie" or media_type_filter == "show":
        want_server_type = "movie" if media_type_filter == "movie" else "tv"
        endpoints = (("movie", "/movie/popular"),) if want_server_type == "movie" else (("tv", "/tv/popular"),)
    else:
        endpoints = (("movie", "/movie/popular"), ("tv", "/tv/popular"))
    with httpx.Client(base_url=settings.tmdb_base_url, headers=_tmdb_headers(), timeout=timeout_for(timeout_seconds)) as client:
        for offset in range(max_pages):
            page = ((start_page - 1 + offset) % 500) + 1  # wrap at TMDB's max
            for media_type, path in endpoints:
                if len(hydrated) >= limit:
                    break
                if release_connection:
                    finish_read_phase(db)
                requested_genre = wanted_genre_lower
                params = {"language": "en-US", "page": page, "include_adult": "false"}
                if requested_genre:
                    from app.services.discovery_feed import canonical_genre
                    requested_genre = canonical_genre(media_type, requested_genre)
                    genre_id = _match_genre_id(_fetch_genre_map(media_type), requested_genre)
                    if genre_id is None:
                        continue
                    path = f"/discover/{media_type}"
                    params["with_genres"] = str(genre_id)
                try:
                    response = client.get(path, params=params)
                    response.raise_for_status()
                except httpx.HTTPError:
                    continue
                results = response.json().get("results", [])
                if release_connection and any("genres" not in item and isinstance(item.get("genre_ids"), list) for item in results):
                    try:
                        mapping = _fetch_genre_map(media_type)
                    except (httpx.HTTPError, TmdbConfigurationError):
                        mapping = {}
                    results = [{**item, "genres": item.get("genres", [
                        {"id": gid, "name": mapping[gid]} for gid in item.get("genre_ids", []) if gid in mapping])}
                        for item in results]
                for item in results:
                    tmdb_id = item.get("id")
                    if not isinstance(tmdb_id, int) or (media_type, tmdb_id) in seen_tmdb_ids:
                        continue
                    seen_tmdb_ids.add((media_type, tmdb_id))
                    item["media_type"] = media_type
                    row = _upsert_title_from_tmdb_result(db, item)
                    if row is None:
                        continue
                    # Skip if already in the caller's exclude set (recently
                    # shown, saved, dismissed). Don't count toward limit —
                    # keep hunting for fresh items across more pages.
                    if row.id in exclude_set:
                        continue
                    # Oct-18 brief §4: enforce genre filter here too so
                    # the deep popular pool can't bypass it. Case-
                    # insensitive membership against ContentTitle.genres.
                    if requested_genre is not None:
                        if requested_genre not in [str(g).lower() for g in (row.genres or [])]:
                            continue
                    hydrated.append(row)
                    if len(hydrated) >= limit:
                        break
            if len(hydrated) >= limit:
                break
    if release_connection:
        finish_read_phase(db)
    else:
        db.commit()
    return hydrated


def list_tmdb_genres() -> list[str]:
    movie_map = _fetch_genre_map("movie")
    tv_map = _fetch_genre_map("tv")
    merged = sorted({*movie_map.values(), *tv_map.values()})
    return merged


def discover_titles_by_genre(
    db: Session,
    genre: str,
    media_type: str = "all",
    limit: int = 40,
    page: int = 1,
) -> list[ContentTitle]:
    genre = genre.strip().lower()
    if not genre:
        return []

    media_type = {"tv": "show", "series": "show", "any": "all"}.get(media_type, media_type)
    requested = {"all", "movie", "show"}
    if media_type not in requested:
        media_type = "all"

    movie_map = _fetch_genre_map("movie")
    tv_map = _fetch_genre_map("tv")
    movie_id = _match_genre_id(movie_map, genre)
    tv_id = _match_genre_id(tv_map, genre)

    if media_type == "movie" and movie_id is None:
        return []
    if media_type == "show" and tv_id is None:
        return []
    if media_type == "all" and movie_id is None and tv_id is None:
        return []

    fetched: list[ContentTitle] = []
    seen_tmdb_ids: set[tuple[str, int]] = set()
    with httpx.Client(base_url=settings.tmdb_base_url, headers=_tmdb_headers(), timeout=timeout_for(15)) as client:
        if media_type in {"all", "movie"} and movie_id is not None:
            response = client.get(
                "/discover/movie",
                params={
                    "language": "en-US",
                    "sort_by": "popularity.desc",
                    "include_adult": "false",
                    "include_video": "false",
                    "with_genres": str(movie_id),
                    "page": page,
                },
            )
            response.raise_for_status()
            for item in response.json().get("results", []):
                tmdb_id = item.get("id")
                if not isinstance(tmdb_id, int) or ("movie", tmdb_id) in seen_tmdb_ids:
                    continue
                seen_tmdb_ids.add(("movie", tmdb_id))
                item["media_type"] = "movie"
                item["genres"] = [
                    {"name": movie_map[g]} for g in item.get("genre_ids", []) if isinstance(g, int) and g in movie_map
                ]
                hydrated = _upsert_title_from_tmdb_result(db, item)
                if hydrated is not None:
                    fetched.append(hydrated)
                if len(fetched) >= limit:
                    db.commit()
                    return fetched[:limit]

        if media_type in {"all", "show"} and tv_id is not None:
            response = client.get(
                "/discover/tv",
                params={
                    "language": "en-US",
                    "sort_by": "popularity.desc",
                    "include_adult": "false",
                    "with_genres": str(tv_id),
                    "page": page,
                },
            )
            response.raise_for_status()
            for item in response.json().get("results", []):
                tmdb_id = item.get("id")
                if not isinstance(tmdb_id, int) or ("series", tmdb_id) in seen_tmdb_ids:
                    continue
                seen_tmdb_ids.add(("series", tmdb_id))
                item["media_type"] = "tv"
                item["genres"] = [
                    {"name": tv_map[g]} for g in item.get("genre_ids", []) if isinstance(g, int) and g in tv_map
                ]
                hydrated = _upsert_title_from_tmdb_result(db, item)
                if hydrated is not None:
                    fetched.append(hydrated)
                if len(fetched) >= limit:
                    db.commit()
                    return fetched[:limit]

    db.commit()
    return fetched[:limit]


_GENRE_MAP_CACHE: dict[str, tuple[float, dict[int, str]]] = {}


def _fetch_genre_map(kind: str) -> dict[int, str]:
    cached = _GENRE_MAP_CACHE.get(kind)
    if cached and monotonic() - cached[0] < 86400:
        return dict(cached[1])
    with httpx.Client(base_url=settings.tmdb_base_url, headers=_tmdb_headers(), timeout=timeout_for(15)) as client:
        response = client.get(f"/genre/{kind}/list", params={"language": "en-US"})
        response.raise_for_status()
    mapping = {
        int(item["id"]): str(item["name"])
        for item in response.json().get("genres", [])
        if isinstance(item, dict) and isinstance(item.get("id"), int) and isinstance(item.get("name"), str)
    }
    _GENRE_MAP_CACHE[kind] = (monotonic(), mapping)
    return dict(mapping)


def _match_genre_id(mapping: dict[int, str], target: str) -> int | None:
    normalized = target.lower()
    for genre_id, name in mapping.items():
        if name.lower() == normalized:
            return genre_id
    return None


def fetch_person_details(person_id: int) -> dict[str, Any]:
    """Fetch person biography + combined credits from TMDB."""
    headers = _tmdb_headers()
    base_url = settings.tmdb_base_url or "https://api.themoviedb.org/3"

    person_resp = httpx.get(f"{base_url}/person/{person_id}", headers=headers, timeout=timeout_for(10))
    person_resp.raise_for_status()
    person_data = person_resp.json()

    credits_resp = httpx.get(f"{base_url}/person/{person_id}/combined_credits", headers=headers, timeout=timeout_for(10))
    credits_resp.raise_for_status()
    credits_data = credits_resp.json()

    profile_path = person_data.get("profile_path")
    profile_url = f"https://image.tmdb.org/t/p/w342{profile_path}" if profile_path else None

    all_credits: list[dict[str, Any]] = []
    seen_ids: set[tuple[str, int]] = set()
    for credit in (credits_data.get("cast") or []) + (credits_data.get("crew") or []):
        if credit.get("adult") is True:
            continue
        cid = credit.get("id")
        if not isinstance(cid, int) or (credit.get("media_type", "movie"), cid) in seen_ids:
            continue
        seen_ids.add((credit.get("media_type", "movie"), cid))
        poster = credit.get("poster_path")
        all_credits.append({
            "tmdb_id": cid,
            "title": credit.get("title") or credit.get("name") or "",
            "media_type": credit.get("media_type", "movie"),
            "poster_url": f"https://image.tmdb.org/t/p/w342{poster}" if poster else None,
            "release_date": credit.get("release_date") or credit.get("first_air_date"),
            "character": credit.get("character"),
            "job": credit.get("job"),
            # Score fields — kept internal (not surfaced in the API
            # response) but used for sorting so the client sees the
            # actor's strongest work first.
            "_vote_average": float(credit.get("vote_average") or 0.0),
            "_vote_count": int(credit.get("vote_count") or 0),
        })

    # Sort by rating desc, with a vote-count floor so a single 10.0
    # from one obscure short doesn't outrank a critically acclaimed
    # feature with hundreds of votes. Credits below the floor go to a
    # secondary tier sorted by release_date so the actor's newest
    # non-mainstream work still surfaces. Bug fix for the prior
    # `credits_data.get("id", 0)` sort key which was constant across
    # every credit and produced insertion-order output.
    VOTE_COUNT_FLOOR = 50

    def _rank(c: dict[str, Any]) -> tuple[int, float, int, str]:
        tier = 1 if c["_vote_count"] >= VOTE_COUNT_FLOOR else 0
        return (
            tier,
            c["_vote_average"] if tier else 0.0,
            c["_vote_count"] if tier else 0,
            c.get("release_date") or "",
        )

    all_credits.sort(key=_rank, reverse=True)
    for c in all_credits:
        c.pop("_vote_average", None)
        c.pop("_vote_count", None)

    return {
        "tmdb_person_id": person_id,
        "name": person_data.get("name", ""),
        "profile_url": profile_url,
        "biography": person_data.get("biography") or None,
        "known_for_department": person_data.get("known_for_department"),
        "birthday": str(person_data["birthday"]) if person_data.get("birthday") else None,
        "place_of_birth": person_data.get("place_of_birth"),
        "credits": all_credits[:24],
    }
