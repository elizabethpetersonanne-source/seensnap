from datetime import date, datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.api.routes import titles as routes
from app.models.content import ContentTitle
from app.models.discovery import DiscoverySession
from app.models.user import User, UserProfile
from app.services import discover_collections as collections, discovery_feed, for_you, tmdb


@pytest.fixture
def owner(db):
    user = User(email=f"{uuid4()}@example.invalid", auth_provider="test")
    db.add(user)
    db.flush()
    db.add(UserProfile(user_id=user.id, username=user.id.hex, display_name="Viewer", country_code="US"))
    db.commit()
    return user


def title(db, number, *, adult=False):
    row = ContentTitle(tmdb_id=number, content_type="movie", title=f"Title {number}",
        poster_url="https://image.invalid/poster", overview="Synopsis", release_date=date(2020, 1, 1),
        genres=["Comedy"], metadata_raw={"adult": adult})
    db.add(row)
    db.flush()
    return row


def forbidden(*args, **kwargs):
    raise AssertionError("Excluded or cached title must not trigger provider requests")


def test_ingestion_preserves_known_flags_against_stale_cached_payloads(db):
    existing = title(db, 1)
    assert tmdb._upsert_title_from_tmdb_result(db, {"id": 1, "media_type": "movie", "adult": True}) is None
    assert tmdb._upsert_title_from_tmdb_result(db, {"id": 2, "media_type": "movie", "adult": True}) is None
    assert db.scalar(select(ContentTitle).where(ContentTitle.tmdb_id == 2)) is None
    assert existing.metadata_raw["adult"] is True
    assert tmdb._upsert_title_from_tmdb_result(db, {"id": 1, "media_type": "movie", "adult": False}) is None
    assert existing.metadata_raw["adult"] is True
    # A fresh complete provider correction can clear the flag.
    assert tmdb._upsert_title_from_tmdb_result(db, {"id": 1, "media_type": "movie", "adult": False}, complete=True) is existing
    assert existing.metadata_raw["adult"] is False


@pytest.mark.parametrize("key", ["trending", "now-in-theaters"])
def test_collections_exclude_flagged_source_rows(db, monkeypatch, key):
    monkeypatch.setattr(collections, "_public_source_payload", lambda *args: {
        "total_pages": 1, "results": [
            {"id": 1, "media_type": "movie", "adult": True, "poster_path": "/adult"},
            {"id": 2, "media_type": "movie", "adult": False, "poster_path": "/allowed"},
        ]})
    rows, more = collections.source_page(db, key, "movie", "US", 1)
    assert [row.tmdb_id for row in rows] == [2]
    assert more is False


def test_collection_pending_and_replay_recheck_flags_and_fill_page(db, owner, monkeypatch):
    rows = [title(db, n) for n in range(1, 6)]
    db.commit()
    calls = []
    def page(db, key, media, region, number):
        calls.append(number)
        return (rows[:4], True) if number == 1 else (rows[4:], False)
    monkeypatch.setattr(collections, "source_page", page)
    first = collections.collection_page(db, owner.id, "trending", limit=2)
    rows[2].metadata_raw = {"adult": True}
    db.commit()
    second = collections.collection_page(db, owner.id, "trending", cursor=first["next_cursor"], limit=2)
    assert [item["id"] for item in second["items"]] == [str(rows[3].id), str(rows[4].id)]
    assert calls == [1, 2]
    rows[3].metadata_raw = {"adult": True}
    db.commit()
    replay = collections.collection_page(db, owner.id, "trending", cursor=first["next_cursor"], limit=2)
    assert [item["id"] for item in replay["items"]] == [str(rows[4].id)]
    assert calls == [1, 2]


def test_for_you_cached_pool_drops_newly_flagged_titles(db, owner, monkeypatch):
    rows = [title(db, n) for n in range(1, 4)]
    db.commit()
    monkeypatch.setattr(tmdb, "fetch_popular_titles", forbidden)
    first = for_you.for_you_recommendations(db, owner.id, preferred_type="movie")
    assert {item.title.id for item in first} == {row.id for row in rows}
    rows[0].metadata_raw = {"adult": True}
    db.commit()
    second = for_you.for_you_recommendations(db, owner.id, preferred_type="movie")
    assert {item.title.id for item in second} == {row.id for row in rows[1:]}


def test_related_cached_ids_drop_newly_flagged_titles(db, monkeypatch):
    source, blocked, allowed = [title(db, n) for n in range(1, 4)]
    source.metadata_raw = {"_seensnap_related": {"at": datetime.now(timezone.utc).isoformat(), "ids": [str(blocked.id), str(allowed.id)]}}
    blocked.metadata_raw = {"adult": True}
    db.commit()
    monkeypatch.setattr(tmdb.httpx, "Client", forbidden)
    assert tmdb.fetch_related_titles(db, source) == [allowed]


def test_swipe_replay_drops_newly_flagged_titles(db, owner, monkeypatch):
    blocked, allowed = title(db, 1, adult=True), title(db, 2)
    session = DiscoverySession(user_id=owner.id, version=1,
        fingerprint=discovery_feed.fingerprint(None, None, "US", "streaming", "swipe"), state={},
        last_response={"items": [{"title_id": str(row.id)} for row in (blocked, allowed)]})
    db.add(session)
    db.commit()
    monkeypatch.setattr(discovery_feed, "private_sources", lambda *args: ([], []))
    response = discovery_feed.get_feed(db, owner.id, cursor=f"{session.id}:0")
    assert [item["title_id"] for item in response["items"]] == [str(allowed.id)]


@pytest.mark.parametrize("route", ["cached", "detail", "tmdb", "related", "videos", "streaming"])
def test_known_adult_detail_routes_return_404_without_provider_calls(db, monkeypatch, route):
    blocked = title(db, 1, adult=True)
    db.commit()
    for name in ("refresh_title_details", "fetch_title_gallery", "fetch_title_videos", "fetch_related_titles", "refresh_streaming_options"):
        monkeypatch.setattr(routes, name, forbidden)
    actions = {
        "cached": lambda: routes.get_title(blocked.id, db, enrich=False),
        "detail": lambda: routes.get_title(blocked.id, db),
        "tmdb": lambda: routes.get_title_by_tmdb_id("movie", 1, db),
        "related": lambda: routes.get_related_titles(blocked.id, db),
        "videos": lambda: routes.get_title_videos(blocked.id, db),
        "streaming": lambda: routes.get_streaming_options(blocked.id, db),
    }
    with pytest.raises(HTTPException) as exc:
        actions[route]()
    assert exc.value.status_code == 404


@pytest.mark.parametrize("lookup", ["detail", "tmdb"])
def test_newly_learned_detail_flag_blocks_response_and_persists(db, monkeypatch, lookup):
    row = title(db, 1)
    db.commit()
    class Client:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def get(self, *args, **kwargs):
            return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"id": 1, "adult": True})
    monkeypatch.setattr(tmdb, "_tmdb_headers", lambda: {})
    monkeypatch.setattr(tmdb.httpx, "Client", Client)
    monkeypatch.setattr(routes, "fetch_title_gallery", forbidden)
    monkeypatch.setattr(routes, "resolve_wikipedia_metadata", forbidden)
    with pytest.raises(HTTPException) as exc:
        routes.get_title(row.id, db) if lookup == "detail" else routes.get_title_by_tmdb_id("movie", 1, db)
    assert exc.value.status_code == 404
    db.expire_all()
    assert db.get(ContentTitle, row.id).metadata_raw["adult"] is True


def test_video_selection_only_returns_official_youtube_trailers_and_teasers(db):
    row = title(db, 1)
    def video(key, **kw):
        return {"key": key, "site": "YouTube", "type": "Trailer", "official": True, **kw}
    payload = [video("teaser", type="Teaser"), video("trailer"), video("fan", official=False),
        video("clip", type="Clip"), video("feature", type="Featurette"), video("vimeo", site="Vimeo"),
        video(""), video("wrong-boolean", official="true"), video(None)]
    client = SimpleNamespace(get=lambda *args, **kwargs: SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"results": payload}))
    assert [item["key"] for item in tmdb.fetch_title_videos(row, client=client)] == ["trailer", "teaser"]
