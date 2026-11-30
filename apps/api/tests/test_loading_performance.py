"""Read-path load regressions: no live accounts or external providers."""
from datetime import date
from uuid import uuid4

from sqlalchemy import event

from app.api.routes.picks import get_my_picks_collections
from app.models.content import ContentTitle
from app.models.social import Watchlist, WatchlistItem
from app.models.user import User
from app.services import discovery_feed as feed, discovery_personalization as personal
from app.services import discover_collections as collections
from app.services import for_you
from app.core.config import settings


def owner(db):
    user = User(id=uuid4(), email=f"{uuid4()}@example.invalid", auth_provider="test")
    db.add(user); db.commit()
    return user


def test_list_preview_query_count_is_constant_and_does_not_load_metadata(db):
    user = owner(db)
    uid = user.id
    titles = [ContentTitle(id=uuid4(), tmdb_id=n, content_type="movie", title=f"Film {n}",
                          metadata_raw={"large_unused_data": "x" * 10000}) for n in range(25)]
    db.add_all(titles); db.flush()
    lists = [Watchlist(owner_user_id=uid, name=f"List {n}") for n in range(30)]
    db.add_all(lists); db.flush()
    db.add_all(WatchlistItem(watchlist_id=wl.id, content_title_id=t.id, added_via="test")
               for wl in lists[:-1] for t in titles)
    db.commit()
    get_my_picks_collections(user, db)  # create canonical queue before measuring
    db.expunge_all()
    user = db.get(User, uid)
    statements = []
    def capture(conn, cursor, sql, params, context, many):
        statements.append(sql)
    event.listen(db.bind, "before_cursor_execute", capture)
    try:
        result = get_my_picks_collections(user, db)
    finally:
        event.remove(db.bind, "before_cursor_execute", capture)
    assert len(result.my_lists) == 30
    assert sum(len(wl.titles) for wl in result.my_lists) == 29 * 20
    assert sorted(wl.total_count for wl in result.my_lists) == [0] + [25] * 29
    assert len(statements) < 20, f"List count expanded SQL work to {len(statements)} statements"
    assert not any("metadata_raw" in sql for sql in statements)


def test_for_you_serializes_before_expiration_without_per_title_reloads(db, monkeypatch):
    user = owner(db)
    db.add_all(ContentTitle(id=uuid4(), tmdb_id=n, content_type="movie", title=f"Film {n}",
        release_date=date(2000, 1, 1), poster_url="https://image.invalid/p.jpg", overview="Story")
        for n in range(80))
    db.commit()
    monkeypatch.setattr(settings, "tmdb_api_key", "")
    statements = []
    def capture(conn, cursor, sql, params, context, many):
        statements.append(sql)
    event.listen(db.bind, "before_cursor_execute", capture)
    try:
        rows = for_you.for_you_recommendations(db, user.id, preferred_type="movie", limit=12)
    finally:
        event.remove(db.bind, "before_cursor_execute", capture)
    assert len(rows) == 12
    single_title_reads = [sql for sql in statements if "FROM content_titles" in sql
                         and "WHERE content_titles.id =" in sql]
    assert not single_title_reads, f"Repeated {len(single_title_reads)} title reloads"


def test_feed_releases_connection_during_catalog_and_trailer_io(db, monkeypatch):
    user = owner(db)
    uid = user.id
    monkeypatch.setattr(settings, "tmdb_api_key", "")
    monkeypatch.setattr(feed, "private_sources", lambda *a: ([], []))
    def catalog(kind, band, page, *args):
        assert not db.in_transaction(), "Catalog wait holds the request transaction"
        return {"rows": [{"id": 10 + band, "media_type": kind, "title": f"Film {band}",
            "release_date": f"{(2020, 2010, 2000, 1960)[band]}-01-01",
            "poster_path": "/poster.jpg", "overview": "Story", "genre_ids": []}], "done": True}
    def video(title):
        assert not db.in_transaction(), "Trailer wait holds the request transaction"
        return {"key": str(title.tmdb_id), "site": "YouTube", "type": "Trailer"}
    monkeypatch.setattr(feed, "catalog_page", catalog)
    monkeypatch.setattr(feed, "_video", video)
    result = feed.get_feed(db, uid, preferred_type="movie", surface="preview", limit=2)
    assert len(result["items"]) == 2
    continued = feed.get_feed(db, uid, preferred_type="movie", surface="preview", limit=2,
                              cursor=result["next_cursor"])
    replay = feed.get_feed(db, uid, preferred_type="movie", surface="preview", limit=2,
                           cursor=result["next_cursor"])
    assert continued == replay
    assert not {i["title_id"] for i in continued["items"]} & {i["title_id"] for i in result["items"]}


def test_evidence_workers_finish_before_database_merges(db, monkeypatch):
    from threading import Event
    first_finished = Event()
    titles = [ContentTitle(id=uuid4(), tmdb_id=n, content_type="movie", title=f"Film {n}") for n in (1, 2)]
    db.add_all(titles); db.commit()
    def fetch(kind, number):
        assert not db.in_transaction()
        if number == 1:
            first_finished.set()
        else:
            assert first_finished.wait(2)
        return {"id": number, "media_type": kind, "title": f"Film {number}",
                "credits": {"cast": [], "crew": []}, "keywords": {"keywords": []}}
    monkeypatch.setattr(personal, "fetch_evidence", fetch)
    assert personal.enrich_evidence(db, titles, "US", limit=2, release_connection=True) == 0
    assert all(t.metadata_raw.get("_discovery_evidence_at") for t in titles)


def test_failed_first_page_leaves_no_cursor_and_retry_recovers(db, monkeypatch):
    import httpx
    import pytest
    from fastapi import HTTPException
    from sqlalchemy import func, select
    from app.models.discovery import DiscoverySession
    user = owner(db); uid = user.id
    monkeypatch.setattr(settings, "tmdb_api_key", "")
    monkeypatch.setattr(feed, "private_sources", lambda *a: ([], []))
    def offline(*args):
        assert not db.in_transaction()
        raise httpx.ConnectError("offline")
    monkeypatch.setattr(feed, "catalog_page", offline)
    with pytest.raises(HTTPException) as failure:
        feed.get_feed(db, uid, preferred_type="movie")
    assert failure.value.status_code == 503
    assert db.scalar(select(func.count(DiscoverySession.id))) == 0
    def catalog(kind, band, page, *args):
        return {"rows": [{"id": 10 + band, "media_type": kind, "title": f"Film {band}",
            "release_date": f"{(2020, 2010, 2000, 1960)[band]}-01-01",
            "poster_path": "/poster.jpg", "overview": "Story", "genre_ids": []}], "done": True}
    monkeypatch.setattr(feed, "catalog_page", catalog)
    result = feed.get_feed(db, uid, preferred_type="movie")
    assert result["status"] == "ready"
    assert result["items"]
    assert db.scalar(select(func.count(DiscoverySession.id))) == 1


def test_public_discover_cache_is_region_and_media_scoped(db, monkeypatch):
    collections._public_source_payload.cache_clear()
    calls = []
    class Response:
        def raise_for_status(self): pass
        def json(self): return {"results": [], "total_pages": 1}
    class Client:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def get(self, path, params):
            assert not db.in_transaction()
            calls.append((path, params))
            return Response()
    monkeypatch.setattr(collections.httpx, "Client", Client)
    monkeypatch.setattr(collections, "_tmdb_headers", lambda: {})
    try:
        for region, media in (("US", "movie"), ("US", "movie"), ("SE", "movie"), ("US", "tv")):
            collections.source_page(db, "trending", media, region, 1, release_connection=True)
        assert len(calls) == 3
    finally:
        collections._public_source_payload.cache_clear()


def test_concurrent_cursor_retries_publish_one_page(db, monkeypatch):
    import pytest
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from sqlalchemy.orm import Session
    from app.models.discovery import DiscoverySession
    from uuid import UUID
    if db.bind.dialect.name != "postgresql":
        pytest.skip("PostgreSQL row locks are verified by the API CI job")
    user = owner(db); uid = user.id
    monkeypatch.setattr(settings, "tmdb_api_key", "")
    monkeypatch.setattr(feed, "private_sources", lambda *a: ([], []))
    barrier = None
    def catalog(kind, band, page, *args):
        if barrier is not None and band == 0:
            barrier.wait(timeout=10)
        return {"rows": [{"id": page * 1000 + band * 100 + n, "media_type": kind,
            "title": f"Film {page} {band} {n}", "release_date": f"{(2020, 2010, 2000, 1960)[band]}-01-01",
            "poster_path": "/p.jpg", "overview": "Story", "genre_ids": []} for n in range(10)], "done": False}
    monkeypatch.setattr(feed, "catalog_page", catalog)
    first = feed.get_feed(db, uid, preferred_type="movie", limit=2)
    cursor = first["next_cursor"]
    sid = UUID(first["session_id"])
    row = db.get(DiscoverySession, sid)
    row.state = {**row.state, "pending": []}
    db.commit()
    barrier = Barrier(2)
    engine = db.get_bind()
    def request():
        with Session(engine) as session:
            return feed.get_feed(session, uid, preferred_type="movie", limit=2, cursor=cursor)
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: request(), range(2)))
    assert results[0]["next_cursor"] == results[1]["next_cursor"]
    assert [x["title"]["id"] for x in results[0]["items"]] == [x["title"]["id"] for x in results[1]["items"]]
    db.expire_all()
    assert db.get(DiscoverySession, sid).version == 2


def test_background_refresh_skips_before_pool_checkout_when_busy(monkeypatch):
    from app.services import swipe_refresh
    calls = []
    def refresh(uid):
        calls.append(uid)
        swipe_refresh.refresh_after_swipe(uuid4())
    monkeypatch.setattr(swipe_refresh, "_refresh_after_swipe", refresh)
    user = uuid4()
    swipe_refresh.refresh_after_swipe(user)
    assert calls == [user]
    swipe_refresh.refresh_after_swipe(user)
    assert calls == [user, user]


def test_visible_recommendations_equal_prefix_of_complete_personal_order():
    from types import SimpleNamespace
    from app.services.taste_candidates import order_personal
    rows = [ContentTitle(id=uuid4(), content_type="movie", title=f"Film {n}",
        metadata_raw={"belongs_to_collection": {"id": n % 4}}) for n in range(60)]
    scores = {row.id: SimpleNamespace(score=90 - n // 10, confidence=.8, breakdown=[])
              for n, row in enumerate(rows)}
    scorer = SimpleNamespace(score=lambda row: scores[row.id],
        candidate_features={row.id: {} for row in rows},
        reasons=SimpleNamespace(connection=lambda row, features: {"anchor": row.title[-1]}))
    full, _ = order_personal(rows, scorer)
    visible, _ = order_personal(rows, scorer, limit=12)
    assert visible == full[:12]
