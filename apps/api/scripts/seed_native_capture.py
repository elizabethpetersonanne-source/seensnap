"""Create fictional screenshot accounts in an EMPTY, disposable localhost DB.

Never run against staging/production. This is a developer capture tool, not an
application seed, customer migration, benchmark, or evidence of live quality.
"""
from __future__ import annotations

import importlib
import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

API_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_ROOT))
CATALOG_PATH = Path(__file__).with_name("native_capture") / "catalog.json"
MAIN_EMAIL = "screenshot@capture.seensnap.invalid"
TEAM_NAME = "Friday Film Club"


def validate_target(environ: dict[str, str]) -> None:
    """Validate BEFORE importing app.db.session or opening a database socket."""
    from sqlalchemy.engine import make_url

    if environ.get("SEENSNAP_CAPTURE_FIXTURE") != "1" or environ.get("ENVIRONMENT") != "local":
        raise ValueError("Capture requires SEENSNAP_CAPTURE_FIXTURE=1 and ENVIRONMENT=local.")
    url = make_url(environ.get("DATABASE_URL", ""))
    if not (url.drivername == "postgresql+psycopg" and url.host == "127.0.0.1"
            and url.port == 55432 and url.database == "seensnap_capture"
            and url.username == "seensnap_capture" and not url.query):
        raise ValueError("Capture requires the isolated 127.0.0.1:55432/seensnap_capture database and user.")
    if environ.get("CONCIERGE_AI_PROVIDER") or environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
        raise ValueError("Do not give the capture environment live AI credentials.")
    if environ.get("TMDB_API_KEY") not in (None, "", "local-capture-only"):
        raise ValueError("Do not give the capture environment live catalog credentials.")
    if environ.get("TMDB_API_KEY") and environ.get("TMDB_BASE_URL") != "http://127.0.0.1:8001/3":
        raise ValueError("The local capture token may only address the localhost fixture provider.")


def fixture_id(kind: str, value: str | int):
    return uuid5(NAMESPACE_URL, f"https://capture.seensnap.invalid/{kind}/{value}")


def load_catalog() -> list[dict]:
    rows = json.loads(CATALOG_PATH.read_text())["titles"]
    identities = set()
    for row in rows:
        key = (row["content_type"], row["tmdb_id"])
        if key in identities or row["content_type"] not in {"movie", "series"}:
            raise ValueError("Duplicate or unsupported catalog identity")
        identities.add(key)
        if not row["poster_url"].startswith("https://image.tmdb.org/t/p/"):
            raise ValueError("Capture catalog needs verified TMDB poster URLs")
        if not row.get("source_url") or not row.get("retrieved_at") or not row.get("title"):
            raise ValueError("Capture catalog provenance is missing")
    return rows


def catalog_metadata(row: dict) -> dict:
    """Only transform fields supplied by the public title API; no made-up tags."""
    cast = [{"id": actor["tmdb_person_id"], "name": actor["name"], "character": actor.get("role", "")}
            for actor in row.get("cast", []) if actor.get("tmdb_person_id")]
    crew = [{"name": row["director"], "job": "Director"}] if row.get("director") else []
    return {"original_language": row.get("language"), "credits": {"cast": cast, "crew": crew},
            "created_by": [{"name": row["creator"]}] if row.get("creator") else [],
            "_capture_catalog_source": row["source_url"],
            "_capture_catalog_retrieved_at": row["retrieved_at"]}


def seed() -> dict:
    validate_target(dict(os.environ))
    # Load settings only after the explicit safety guard. The runner must set
    # all relevant variables so an unrelated local .env cannot alter the target.
    from app.core.config import settings
    if settings.database_url != os.environ["DATABASE_URL"] or settings.environment != "local":
        raise ValueError("Loaded application settings differ from the guarded capture target.")
    if settings.concierge_ai_provider or settings.gcp_project_id or settings.gcs_bucket_name:
        raise ValueError("Capture must not load cloud-provider settings from .env.")
    for path in (API_ROOT / "app/models").glob("*.py"):
        importlib.import_module(f"app.models.{path.stem}")
    from sqlalchemy import select, func, text
    from app.db.session import SessionLocal
    from app.models.content import ContentTitle
    from app.models.social import WatchlistItem
    from app.models.user import User, UserProfile, UserPreferences
    from app.schemas.team import TeamCreateRequest
    from app.services.ai_consent import POLICY_VERSION, set_concierge_consent
    from app.services.eligibility import AGE_POLICY_VERSION, attest_age
    from app.services.feed import create_wall_post
    from app.services.follows import follow_user
    from app.services.for_you import for_you_recommendations
    from app.services.teams import create_team, join_team_by_invite_code, add_title_to_team
    from app.services.title_state import rate_title, save_title
    from app.services.taste import record_swipe, refresh_taste_profile, build_scene_dna_response
    from app.services.watchlists import ensure_default_watchlists, create_watchlist

    with SessionLocal() as db:
        revision = db.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        if revision != "20261216_0047":
            raise ValueError("Migrate the disposable database to the reviewed capture schema first.")
        if db.scalar(select(func.count()).select_from(User)) or db.scalar(select(func.count()).select_from(ContentTitle)):
            raise ValueError("Capture refuses a nonempty user/catalog database. Recreate the disposable DB to retry.")
        titles = {}
        for row in load_catalog():
            title = ContentTitle(id=fixture_id(row["content_type"], row["tmdb_id"]),
                tmdb_id=row["tmdb_id"], content_type=row["content_type"], title=row["title"],
                original_title=row.get("original_title"), overview=row["overview"],
                poster_url=row["poster_url"], backdrop_url=row.get("backdrop_url"), genres=row["genres"],
                release_date=date.fromisoformat(row["release_date"]), runtime_minutes=row.get("runtime_minutes"),
                season_count=row.get("season_count"), tmdb_vote_average=row.get("tmdb_rating"),
                metadata_raw=catalog_metadata(row))
            db.add(title)
            titles[row["title"]] = title
        users = []
        for email, username, display_name in (
            (MAIN_EMAIL, "alex_movies", "Alex Morgan"),
            ("jordan@capture.seensnap.invalid", "jordan_film", "Jordan Lee"),
            ("sam@capture.seensnap.invalid", "sam_cinema", "Sam Rivera"),
        ):
            user = User(id=fixture_id("account", email), email=email, auth_provider="dev", is_demo=False)
            db.add(user)
            db.flush()
            db.add(UserProfile(user_id=user.id, username=username, display_name=display_name,
                favorite_genres=["Comedy", "Drama", "Mystery"], country_code="US",
                bio="Character-driven stories, clever comedies and movie nights with friends."))
            db.add(UserPreferences(user_id=user.id, onboarding_completed=True,
                connected_streaming_services=[], preferred_regions=["US"], notifications_enabled=False))
            users.append(user)
        db.commit()
        for user in users:
            attest_age(db, user.id, over_18=True, policy_version=AGE_POLICY_VERSION)
            # This represents the fictional adult's affirmative choice. It
            # never consents on behalf of a customer and no AI call is made.
            set_concierge_consent(db, user.id, granted=True, policy_version=POLICY_VERSION)
            ensure_default_watchlists(db, user.id)
        main, jordan, sam = users
        ratings = [
            ("Little Miss Sunshine", 10), ("The Grand Budapest Hotel", 9),
            ("Fantastic Mr. Fox", 9), ("The Royal Tenenbaums", 8), ("Lady Bird", 8),
            ("Soul", 8), ("The Bear", 8), ("Ted Lasso", 9),
        ]
        for name, score in ratings:
            rate_title(db, main.id, titles[name].id, score)
        for name in ("Past Lives", "The Holdovers", "Arrival"):
            save_title(db, main.id, titles[name].id)
        record_swipe(db, main.id, title_id=titles["Everything Everywhere All at Once"].id,
                     direction="right", source_surface="swipe", idempotency_key="capture-positive-1")
        follow_user(db, main.id, jordan.id)
        follow_user(db, main.id, sam.id)
        for person, selections in ((jordan, [("Knives Out", 9), ("Moonrise Kingdom", 8)]),
                                   (sam, [("Her", 9), ("The Farewell", 8)])):
            for name, score in selections:
                rate_title(db, person.id, titles[name].id, score)
        for person, name in ((jordan, "Hunt for the Wilderpeople"), (sam, "Amélie")):
            save_title(db, person.id, titles[name].id)
        team = create_team(db, main, TeamCreateRequest(name=TEAM_NAME, visibility="private", icon="🎬",
            description="Our next movie night starts here."))
        for person in (jordan, sam):
            join_team_by_invite_code(db, person, team.invite_code)
        for person, name, note in ((jordan, "Knives Out", "A clever mystery for our next movie night."),
                                   (sam, "The Grand Budapest Hotel", "The one we keep coming back to."),
                                   (main, "The Holdovers", "On our weekend watch list.")):
            add_title_to_team(db, team=team, actor_user_id=person.id, content_title_id=titles[name].id,
                              note=note, suggested_rank=None, also_post_to_feed=False)
        watchlist = create_watchlist(db, main.id, name="Friday night favorites",
            description="Smart comedies and stories that stay with you.", visibility="public")
        for name in ("Little Miss Sunshine", "The Grand Budapest Hotel", "Fantastic Mr. Fox", "Lady Bird"):
            db.add(WatchlistItem(watchlist_id=watchlist.id, content_title_id=titles[name].id, added_via="manual"))
        db.commit()
        create_wall_post(db, actor_user_id=jordan.id, content_title_id=titles["Knives Out"].id,
            caption="Clever from start to finish. Adding this to our next movie night.", rating=9, share_to_team_id=None)
        create_wall_post(db, actor_user_id=sam.id, content_title_id=titles["Her"].id,
            caption="One of those stories that stays with you.", rating=9, share_to_team_id=None)
        refresh_taste_profile(db, main.id)
        # Warm only the real product algorithms. Never store invented match
        # scores, explanations, response payloads, reviews, likes or statistics.
        picks = for_you_recommendations(db, main.id, preferred_type="movie", limit=12)
        scene = build_scene_dna_response(db, main.id)
        db.commit()
        return {"fixture": "synthetic-local-only", "email": MAIN_EMAIL,
                "display_name": "Alex Morgan", "team_name": TEAM_NAME, "team_id": str(team.id),
                "catalog_titles": len(titles), "fictional_accounts": len(users), "ratings": len(ratings),
                "for_you_computed_count": len(picks), "scene_dna_computed": scene is not None,
                "concierge": "landing only; no AI provider or fabricated results",
                "not_evidence_of": ["production performance", "real customer recommendations", "live purchases"]}


if __name__ == "__main__":
    print(json.dumps(seed(), indent=2))
