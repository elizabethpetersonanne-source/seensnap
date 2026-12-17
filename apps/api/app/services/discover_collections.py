"""Real-source Discover collections with owner-scoped, replayable continuation."""

import copy
from functools import lru_cache
import time
from datetime import datetime, timedelta, timezone
from uuid import UUID
import httpx
from fastapi import HTTPException
from sqlalchemy import select
from app.core.config import settings
from app.models.content import ContentTitle
from app.models.discovery import DiscoverySession
from app.models.user import UserProfile
from app.services.tmdb import _tmdb_headers, _upsert_title_from_tmdb_result, _fetch_genre_map, TmdbConfigurationError
from app.services.title_compatibility import scorer_for_user
from app.services.discovery_decisions import excluded_title_ids
from app.services.catalog_policy import is_adult_title


@lru_cache(maxsize=128)
def _public_source_payload(key, media, region, page, cache_window):
    # Only public TMDB data is shared. No account, scores, exclusions or
    # private lists enter this bounded five-minute cache; failures aren't cached.
    path = f"/trending/{media}/week" if key == "trending" else "/movie/now_playing"
    params = {"page": page, "language": "en-US"}
    if key == "now-in-theaters":
        params["region"] = region
    with httpx.Client(
        base_url=settings.tmdb_base_url, headers=_tmdb_headers(), timeout=15
    ) as client:
        response = client.get(path, params=params)
        response.raise_for_status()
        payload = response.json()
    # Resolve genres during the HTTP phase too: the generic upsert would
    # otherwise lazily fetch the genre map after checking out SQL.
    rows, mappings = [], {}
    for item in payload.get("results", []):
        kind = "movie" if key == "now-in-theaters" else item.get("media_type") if media == "all" else media
        if kind not in ("movie", "tv"):
            continue
        raw = {**item, "media_type": kind}
        if "genres" not in raw and isinstance(raw.get("genre_ids"), list):
            if kind not in mappings:
                mappings[kind] = _fetch_genre_map(kind)
            raw["genres"] = [{"id": gid, "name": mappings[kind][gid]}
                             for gid in raw["genre_ids"] if gid in mappings[kind]]
        rows.append(raw)
    return {**payload, "results": rows}


def source_page(db, key, media, region, page, *, release_connection=False):
    if release_connection:
        from app.db.read_phases import finish_read_phase
        finish_read_phase(db)
    payload = _public_source_payload(key, media, region, page, int(time.monotonic() // 300))
    rows = []
    for item in payload.get("results", []):
        kind = "movie" if key == "now-in-theaters" else media
        if kind == "all":
            kind = item.get("media_type")
        if kind not in ("movie", "tv"):
            continue
        row = _upsert_title_from_tmdb_result(db, {**item, "media_type": kind})
        if row and row.poster_url and not is_adult_title(row):
            rows.append(row)
    return rows, page < min(500, int(payload.get("total_pages") or page))


def region_for_user(db, user_id):
    profile = db.get(UserProfile, user_id)
    return ((profile.country_code if profile else None) or "US").upper()


def source_landing(db, user_id, key, media, limit, region=None):
    from app.api.routes.discover import _to_title_response

    region = region or region_for_user(db, user_id)
    rows = []
    for page in range(1, 4):
        found, more = source_page(db, key, media, region, page, release_connection=True)
        rows.extend(row for row in found if not is_adult_title(row))
        if len(rows) >= limit or not more:
            break
    result = dict(
        source_mode="tmdb_trending" if key == "trending" else "now_in_theaters",
        display_label="Trending this week" if key == "trending" else f"In theaters now · {region}",
        generated_at=datetime.now(timezone.utc).isoformat(),
        items=[_to_title_response(t) for t in rows[:limit]],
    )
    db.commit()
    return result


def collection_page(db, user_id, key, media="movie", cursor=None, limit=20):
    from app.api.routes.discover import _to_title_response

    if key not in {"for-you", "trending", "now-in-theaters"}:
        raise HTTPException(404, detail="Collection not found")
    if key == "now-in-theaters":
        media = "movie"
    region = region_for_user(db, user_id)
    from app.core.scenedna_config import SCORE_VERSION
    fingerprint = f"collection_v2:{key}:{media}:{region}" + (f":{SCORE_VERSION}" if key == "for-you" else "")
    now = datetime.now(timezone.utc)
    if cursor:
        try:
            sid, version = cursor.split(":")
            sid = UUID(sid)
            version = int(version)
        except (ValueError, TypeError):
            raise HTTPException(409, detail="Refresh this collection to continue.")
        session = db.scalar(
            select(DiscoverySession)
            .where(DiscoverySession.id == sid, DiscoverySession.user_id == user_id)
            .with_for_update()
        )
        if (
            session is None
            or session.fingerprint != fingerprint
            or now - session.created_at.replace(tzinfo=timezone.utc) > timedelta(hours=24)
        ):
            raise HTTPException(
                409, detail="Your collection or region changed. Refresh to continue."
            )
        if version == session.version - 1 and session.last_response:
            response = copy.deepcopy(session.last_response)
            excluded = excluded_title_ids(db, user_id) if key == "for-you" else set()
            rows = db.scalars(
                select(ContentTitle).where(
                    ContentTitle.id.in_([UUID(item["id"]) for item in response["items"]])
                )
            ).all()
            by_id = {str(t.id): t for t in rows if t.id not in excluded and not is_adult_title(t)}
            scorer = scorer_for_user(db, user_id, by_id.values())
            response["items"] = [item for item in response["items"] if item["id"] in by_id]
            for item in response["items"]:
                match = scorer.score(by_id[item["id"]]).model_dump(mode="json")
                previous = item.get("scenedna") or {}
                if {k: v for k, v in previous.items() if k != "computed_at"} != {
                    k: v for k, v in match.items() if k != "computed_at"
                }:
                    item["scenedna"] = match
            return response
        if version != session.version:
            raise HTTPException(409, detail="Refresh this collection to continue.")
    else:
        state = {"pending": [], "served": [], "page": 1, "more": True}
        if key == "for-you":
            from app.services.for_you import for_you_recommendations

            recs = for_you_recommendations(
                db,
                user_id,
                preferred_type="movie" if media == "movie" else "show",
                all_candidates=True,
            )
            state.update(pending=[str(r.title.id) for r in recs], more=False)
        session = DiscoverySession(user_id=user_id, fingerprint=fingerprint, state=state)
        db.add(session)
        db.flush()
    state = copy.deepcopy(session.state)
    excluded = excluded_title_ids(db, user_id) if key == "for-you" else set()
    items = []
    pages_fetched = 0
    # Re-check cached IDs before counting them toward the page. Continue the
    # real source when exclusions leave gaps, within the existing 3-page cap.
    while len(items) < limit:
        while state["pending"] and len(items) < limit:
            key_id = state["pending"].pop(0)
            state["served"].append(key_id)
            title = db.get(ContentTitle, UUID(key_id))
            if title is not None and title.id not in excluded and not is_adult_title(title):
                items.append(title)
        if len(items) >= limit or not state["more"] or pages_fetched >= 3:
            break
        rows, more = source_page(db, key, media, region, state["page"])
        seen = set(state["pending"]) | set(state["served"])
        for row in rows:
            if str(row.id) not in seen and not is_adult_title(row):
                state["pending"].append(str(row.id))
                seen.add(str(row.id))
        state["more"] = more
        state["page"] += 1
        pages_fetched += 1
    scorer = scorer_for_user(db, user_id, items)
    result_items = []
    for title in items:
        dto = _to_title_response(title)
        dto.scenedna = scorer.score(title)
        result_items.append(dto.model_dump(mode="json"))
    session.version += 1
    more = bool(state["pending"] or state["more"])
    response = {
        "items": result_items,
        "next_cursor": f"{session.id}:{session.version}" if more else None,
        "has_more": more,
        "region": region,
        "media": media,
        "collection": key,
        "source_mode": "scenedna"
        if key == "for-you"
        else "tmdb_trending"
        if key == "trending"
        else "now_in_theaters",
        "display_label": "For You"
        if key == "for-you"
        else "Trending this week"
        if key == "trending"
        else f"In theaters now · {region}",
    }
    session.state = state
    session.last_response = response
    db.commit()
    return response
