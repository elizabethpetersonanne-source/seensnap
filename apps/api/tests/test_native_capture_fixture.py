"""Safety and real-domain checks for the isolated screenshot fixture."""
from contextlib import contextmanager
import importlib

import pytest
from sqlalchemy import text, select, func

from scripts.seed_native_capture import validate_target, load_catalog, seed, MAIN_EMAIL


def capture_env():
    return {"SEENSNAP_CAPTURE_FIXTURE": "1", "ENVIRONMENT": "local",
            "DATABASE_URL": "postgresql+psycopg://seensnap_capture@127.0.0.1:55432/seensnap_capture"}


@pytest.mark.parametrize("override", [
    {"ENVIRONMENT": "staging"}, {"SEENSNAP_CAPTURE_FIXTURE": "0"},
    {"DATABASE_URL": "postgresql+psycopg://seensnap_capture@db.example:55432/seensnap_capture"},
    {"DATABASE_URL": "postgresql+psycopg://seensnap_capture@127.0.0.1:5432/seensnap_capture"},
    {"DATABASE_URL": "postgresql+psycopg://seensnap_capture@127.0.0.1:55432/customer_db"},
    {"DATABASE_URL": "postgresql+psycopg://seensnap_capture@127.0.0.1:55432/seensnap_capture?host=/cloudsql/live"},
    {"CONCIERGE_AI_PROVIDER": "vertex"}, {"GOOGLE_APPLICATION_CREDENTIALS": "/tmp/key.json"},
    {"TMDB_API_KEY": "live-secret"},
    {"TMDB_API_KEY": "local-capture-only", "TMDB_BASE_URL": "https://api.themoviedb.org/3"},
])
def test_capture_refuses_remote_or_credentialed_target(override):
    with pytest.raises(ValueError):
        validate_target({**capture_env(), **override})


def test_exact_loopback_target_and_public_catalog():
    validate_target(capture_env())
    rows = load_catalog()
    assert len(rows) >= 24
    assert all("scenedna" not in row and "score" not in row for row in rows)
    assert all("capture.seensnap.invalid" not in row["source_url"] for row in rows)


def test_seed_creates_actual_ratings_lists_and_scene_dna_and_refuses_reuse(db, monkeypatch):
    from app.core.config import settings
    from app.db.base import Base
    from app.models.user import User
    from app.models.social import RankedFavorite, Rating, TeamRanking, WatchlistItem
    from app.services.taste import build_scene_dna_response
    # SQLite exercises the domain fixture; PostgreSQL migrations/concurrency
    # remain the macOS capture workflow's separate required gate.
    for path in (__import__("pathlib").Path(__file__).parents[1] / "app/models").glob("*.py"):
        importlib.import_module(f"app.models.{path.stem}")
    Base.metadata.create_all(db.get_bind(), tables=[table for table in Base.metadata.tables.values()
                                                   if table.name != "preview_sessions"])
    db.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
    db.execute(text("INSERT INTO alembic_version VALUES ('20261216_0047')"))
    db.commit()
    for key, value in capture_env().items():
        monkeypatch.setenv(key, value)
    for key in ("CONCIERGE_AI_PROVIDER", "GOOGLE_APPLICATION_CREDENTIALS", "TMDB_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(settings, "database_url", capture_env()["DATABASE_URL"])
    monkeypatch.setattr(settings, "environment", "local")
    for key in ("concierge_ai_provider", "gcp_project_id", "gcs_bucket_name", "tmdb_api_key"):
        monkeypatch.setattr(settings, key, "")
    monkeypatch.setattr(settings, "discovery_style_enrichment", False)
    @contextmanager
    def session():
        yield db
    monkeypatch.setattr("app.db.session.SessionLocal", session)
    report = seed()
    owner = db.scalar(select(User).where(User.email == MAIN_EMAIL))
    assert db.scalar(select(func.count()).select_from(Rating).where(Rating.user_id == owner.id)) == 8
    assert db.scalar(select(func.count()).select_from(RankedFavorite).where(RankedFavorite.user_id == owner.id)) == 8
    assert db.scalar(select(func.count()).select_from(TeamRanking)) == 3
    assert db.scalar(select(func.count()).select_from(WatchlistItem)) >= 10
    assert build_scene_dna_response(db, owner.id).has_signal is True
    assert report["for_you_computed_count"] > 0
    with pytest.raises(ValueError, match="nonempty"):
        seed()
    # Only the upstream public catalog transport is a fixture. Exercise the
    # unmodified Swipe builder, owner exclusions, scoring and pagination.
    monkeypatch.setenv("TMDB_API_KEY", "local-capture-only")
    monkeypatch.setenv("TMDB_BASE_URL", "http://127.0.0.1:8001/3")
    from fastapi.testclient import TestClient
    from scripts.native_capture.provider import app
    from app.services.discovery_feed import get_feed
    monkeypatch.setattr(settings, "tmdb_api_key", "local-capture-only")
    monkeypatch.setattr(settings, "tmdb_base_url", "http://127.0.0.1:8001/3")
    monkeypatch.setattr("httpx.Client", lambda *args, **kwargs: TestClient(app, base_url="http://testserver/3"))
    deck = get_feed(db, owner.id, limit=12)
    assert deck["items"]
    known = set(db.scalars(select(Rating.content_title_id).where(Rating.user_id == owner.id)))
    assert all(__import__("uuid").UUID(item["title"]["id"]) not in known for item in deck["items"])


def test_provider_never_returns_app_scores_or_invented_availability(monkeypatch):
    for key, value in {**capture_env(), "TMDB_API_KEY": "local-capture-only",
                       "TMDB_BASE_URL": "http://127.0.0.1:8001/3"}.items():
        monkeypatch.setenv(key, value)
    from fastapi.testclient import TestClient
    from scripts.native_capture.provider import app
    with TestClient(app) as client:
        result = client.get("/3/discover/movie", params={"with_genres": 35, "primary_release_date.lte": "2010-01-01"}).json()
        assert result["results"]
        assert all(35 in row["genre_ids"] and row["release_date"] <= "2010-01-01" for row in result["results"])
        assert all("scenedna" not in row and "score" not in row for row in result["results"])
        assert client.get("/3/movie/773/watch/providers").json()["results"] == {}
        assert client.get("/3/movie/773/recommendations").json()["results"] == []
        assert client.get("/3/movie/773/videos").json()["results"] == []
        assert client.get("/3/movie/now_playing").json()["results"] == []
        assert client.get("/3/discover/movie?page=2").json()["results"] == []
