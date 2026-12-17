from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from pydantic import BaseModel

from app.api.dependencies import CurrentUser, DbSession
from app.core.config import settings
from app.models.taste import SwipeRecord
from app.models.user import User, UserPreferences, UserProfile
from app.schemas.taste import HotTakeResponse, SceneDnaResponse, TasteAlignmentResponse, TasteEvolutionResponse
from app.schemas.user import (
    PreferencesResponse,
    PreferencesUpdateRequest,
    ProfileResponse,
    ProfileUpdateRequest,
)
from app.services.taste import build_scene_dna_response, get_hot_takes, get_taste_alignment, get_taste_evolution

ONBOARDING_CALIBRATION_TARGET = 5


class OnboardingProgressResponse(BaseModel):
    signal_count: int
    rated_count: int = 0
    target: int
    completed: bool

SUPPORTED_STREAMING_SERVICES = {
    "netflix",
    "prime_video",
    "apple_tv_plus",
    "hbo_max",
    "disney_plus",
    "hulu",
    "paramount_plus",
    "peacock",
}

router = APIRouter()


@router.get("", response_model=ProfileResponse)
def get_me(current_user: CurrentUser, db: DbSession) -> ProfileResponse:
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == current_user.id))
    if profile is None:
        return ProfileResponse(
            user_id=current_user.id,
            email=current_user.email,
            username="pending",
            display_name="SeenSnap User",
            favorite_genres=[],
            country_code="US",
            avatar_url=None,
            bio=None,
        )
    return ProfileResponse(
        user_id=current_user.id,
        email=current_user.email,
        username=profile.username,
        display_name=profile.display_name,
        favorite_genres=profile.favorite_genres,
        country_code=profile.country_code,
        avatar_url=profile.avatar_url,
        bio=profile.bio,
    )


class UsernameAvailabilityResponse(BaseModel):
    available: bool
    reason: str | None = None
    normalized: str | None = None


@router.get("/username-check", response_model=UsernameAvailabilityResponse)
def check_username_availability(
    username: str,
    current_user: CurrentUser,
    db: DbSession,
) -> UsernameAvailabilityResponse:
    """Live-check whether a username is available. Called from the
    onboarding Basics step as the user types (with a small debounce on
    the client). Case-insensitive; owner sees their own current
    username as available (so editing then reverting doesn't confuse
    the form)."""
    candidate = (username or "").strip().lower()
    if len(candidate) < 3:
        return UsernameAvailabilityResponse(available=False, reason="too_short", normalized=candidate)
    if len(candidate) > 40:
        return UsernameAvailabilityResponse(available=False, reason="too_long", normalized=candidate)
    # Restrict to a safe URL-friendly charset. Matches how profile
    # links get shared and prevents zero-width / homoglyph tricks.
    import re
    if not re.match(r"^[a-z0-9_.]+$", candidate):
        return UsernameAvailabilityResponse(available=False, reason="invalid_chars", normalized=candidate)
    duplicate = db.scalar(
        select(UserProfile).where(
            func.lower(UserProfile.username) == candidate,
            UserProfile.user_id != current_user.id,
        )
    )
    if duplicate is not None:
        return UsernameAvailabilityResponse(available=False, reason="taken", normalized=candidate)
    return UsernameAvailabilityResponse(available=True, normalized=candidate)


@router.patch("", response_model=ProfileResponse)
def patch_me(payload: ProfileUpdateRequest, current_user: CurrentUser, db: DbSession) -> ProfileResponse:
    from app.services.content_moderation import check_text
    check_text(payload.username, payload.display_name, payload.bio)
    profile = _ensure_profile(db, current_user.id, current_user.email)

    if payload.username is not None:
        candidate = payload.username.strip().lower()
        if len(candidate) < 3:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username must be at least 3 characters")
        import re
        if not re.fullmatch(r'[a-z0-9_.]{3,40}',candidate):
            raise HTTPException(400,detail='Use 3–40 letters, numbers, underscores or periods for your username.')
        if db.bind.dialect.name == 'postgresql':
            db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:username, 0))'),{'username':'username:'+candidate})
        duplicate = db.scalar(
            select(UserProfile).where(func.lower(UserProfile.username) == candidate, UserProfile.user_id != current_user.id)
        )
        if duplicate is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username is already taken")
        profile.username = candidate

    if payload.display_name is not None:
        display_name = payload.display_name.strip()
        if not display_name:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Display name cannot be empty")
        profile.display_name = display_name

    if payload.bio is not None:
        profile.bio = payload.bio.strip() if payload.bio.strip() else None

    if payload.avatar_url is not None:
        avatar = payload.avatar_url.strip()
        if avatar and avatar != profile.avatar_url:
            raise HTTPException(400, detail="Use Upload Photo to choose and check a new profile picture.")
        if '/media-assets/' in avatar:
            from uuid import UUID
            from app.models.team_state import MediaAsset
            try: asset_id=UUID(avatar.rsplit('/',1)[-1])
            except ValueError: raise HTTPException(400,detail='Invalid profile photo.')
            asset=db.get(MediaAsset,asset_id)
            if asset is None or asset.owner_user_id!=current_user.id or asset.purpose!='avatar':
                raise HTTPException(400,detail='Choose your own uploaded profile photo.')
        profile.avatar_url = avatar if avatar else None

    if payload.country_code is not None:
        profile.country_code = payload.country_code.upper()

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409,detail="Profile changed. That username may already be taken; please try another.")
    db.refresh(profile)
    return ProfileResponse(
        user_id=current_user.id,
        email=current_user.email,
        username=profile.username,
        display_name=profile.display_name,
        favorite_genres=profile.favorite_genres,
        country_code=profile.country_code,
        avatar_url=profile.avatar_url,
        bio=profile.bio,
    )


@router.post("/avatar", response_model=ProfileResponse)
def upload_avatar(
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
    file: UploadFile = File(...),
    safety_review_consent: bool = Form(False),
) -> ProfileResponse:
    from app.db.read_phases import finish_read_phase
    from app.services.media_assets import prepare_public_image
    # Authentication has only read data. Release its connection while the
    # provider checks the selected photo; never hold a row lock across I/O.
    user_id, email = current_user.id, current_user.email
    finish_read_phase(db)
    checked_data = prepare_public_image(file.file, consent=safety_review_consent is True)
    profile = _ensure_profile(db, user_id, email)
    from app.services.media_assets import store_image, remove_owned_asset
    db.scalar(select(User.id).where(User.id == current_user.id).with_for_update())
    db.refresh(profile)
    old_url = profile.avatar_url
    profile.avatar_url = store_image(db, current_user.id, file.file, 'avatar', checked_data=checked_data)
    remove_owned_asset(db, old_url, owner_id=current_user.id)
    db.commit()
    db.refresh(profile)
    return ProfileResponse(
        user_id=current_user.id,
        email=current_user.email,
        username=profile.username,
        display_name=profile.display_name,
        favorite_genres=profile.favorite_genres,
        country_code=profile.country_code,
        avatar_url=profile.avatar_url,
        bio=profile.bio,
    )


@router.delete("/avatar", response_model=ProfileResponse)
def delete_avatar(current_user: CurrentUser, db: DbSession) -> ProfileResponse:
    profile = _ensure_profile(db, current_user.id, current_user.email)
    from app.services.media_assets import remove_owned_asset
    db.scalar(select(User.id).where(User.id == current_user.id).with_for_update())
    db.refresh(profile)
    remove_owned_asset(db, profile.avatar_url, owner_id=current_user.id)
    profile.avatar_url = None
    db.commit()
    db.refresh(profile)
    return ProfileResponse(
        user_id=current_user.id,
        email=current_user.email,
        username=profile.username,
        display_name=profile.display_name,
        favorite_genres=profile.favorite_genres,
        country_code=profile.country_code,
        avatar_url=profile.avatar_url,
        bio=profile.bio,
    )


def _to_prefs_response(preferences: UserPreferences) -> PreferencesResponse:
    return PreferencesResponse(
        notifications_enabled=preferences.notifications_enabled,
        preferred_regions=preferences.preferred_regions,
        connected_streaming_services=preferences.connected_streaming_services,
        instagram_share_default=preferences.instagram_share_default,
        onboarding_completed=preferences.onboarding_completed,
        profile_visibility=preferences.profile_visibility,
        show_activity=preferences.show_activity,
        show_teams=preferences.show_teams,
        show_public_lists=preferences.show_public_lists,
        notification_channels=dict(preferences.notification_channels or {}),
    )


@router.get("/preferences", response_model=PreferencesResponse)
def get_preferences(current_user: CurrentUser, db: DbSession) -> PreferencesResponse:
    preferences = db.scalar(select(UserPreferences).where(UserPreferences.user_id == current_user.id))
    if preferences is None:
        return PreferencesResponse(
            notifications_enabled=True,
            preferred_regions=["US"],
            connected_streaming_services=[],
            instagram_share_default=True,
        )
    return _to_prefs_response(preferences)


@router.patch("/preferences", response_model=PreferencesResponse)
def patch_preferences(
    payload: PreferencesUpdateRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> PreferencesResponse:
    # Serialize partial preference updates with draft saves/completion. This also
    # prevents two first writes from racing to create the same preference row.
    db.scalar(select(User.id).where(User.id == current_user.id).with_for_update())
    preferences = db.scalar(select(UserPreferences).where(UserPreferences.user_id == current_user.id))
    if preferences is None:
        preferences = UserPreferences(user_id=current_user.id)
        db.add(preferences)
        db.flush()

    if payload.connected_streaming_services is not None:
        normalized: list[str] = []
        seen: set[str] = set()
        for service in payload.connected_streaming_services:
            key = service.strip().lower()
            if not key or key in seen:
                continue
            if key not in SUPPORTED_STREAMING_SERVICES:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Unsupported streaming service: {service}",
                )
            normalized.append(key)
            seen.add(key)
        preferences.connected_streaming_services = normalized

    if payload.preferred_regions is not None:
        region = payload.preferred_regions[0].strip().upper()
        if len(region) != 2 or not region.isascii() or not region.isalpha():
            raise HTTPException(422, detail="Use a two-letter country code")
        preferences.preferred_regions = [region]
        profile = _ensure_profile(db, current_user.id, current_user.email)
        profile.country_code = region
    if payload.onboarding_completed is not None:
        preferences.onboarding_completed = payload.onboarding_completed
    if payload.notifications_enabled is not None:
        preferences.notifications_enabled = payload.notifications_enabled
    if payload.profile_visibility is not None:
        preferences.profile_visibility = payload.profile_visibility
    if payload.show_activity is not None:
        preferences.show_activity = payload.show_activity
    if payload.show_teams is not None:
        preferences.show_teams = payload.show_teams
    if payload.show_public_lists is not None:
        preferences.show_public_lists = payload.show_public_lists
    if payload.notification_channels is not None:
        # Merge into existing dict so partial updates don't drop other keys.
        merged = dict(preferences.notification_channels or {})
        merged.update({str(k): bool(v) for k, v in payload.notification_channels.items()})
        preferences.notification_channels = merged

    from app.services.taste_invalidation import invalidate_taste
    invalidate_taste(db, current_user.id)
    db.commit()
    db.refresh(preferences)
    return _to_prefs_response(preferences)


@router.get("/onboarding-progress", response_model=OnboardingProgressResponse)
def get_onboarding_progress(current_user: CurrentUser, db: DbSession) -> OnboardingProgressResponse:
    """Count how many calibration swipes the user has recorded. Used by the client to
    resume onboarding at the right position after app kill/relaunch."""
    signal_count = int(
        db.scalar(
            select(func.count(SwipeRecord.id)).where(
                SwipeRecord.user_id == current_user.id,
                SwipeRecord.source_surface == "onboarding_calibration",
            )
        )
        or 0
    )
    prefs = db.scalar(select(UserPreferences).where(UserPreferences.user_id == current_user.id))
    completed = bool(prefs.onboarding_completed) if prefs else False
    from app.models.social import Rating
    rated_count = int(db.scalar(select(func.count()).select_from(Rating).where(Rating.user_id == current_user.id)) or 0)
    return OnboardingProgressResponse(
        signal_count=signal_count,
        rated_count=rated_count,
        target=ONBOARDING_CALIBRATION_TARGET,
        completed=completed,
    )


@router.get("/hot-takes", response_model=list[HotTakeResponse])
def get_my_hot_takes(current_user: CurrentUser, db: DbSession) -> list[HotTakeResponse]:
    return get_hot_takes(db, current_user.id)


@router.get("/taste-evolution", response_model=TasteEvolutionResponse)
def get_my_taste_evolution(current_user: CurrentUser, db: DbSession) -> TasteEvolutionResponse:
    return get_taste_evolution(db, current_user.id)


@router.get("/taste-alignment", response_model=TasteAlignmentResponse)
def get_my_taste_alignment(
    current_user: CurrentUser,
    db: DbSession,
    limit: int = Query(default=5, ge=1, le=20),
) -> TasteAlignmentResponse:
    return get_taste_alignment(db, current_user.id, limit=limit)


@router.get("/scene-dna", response_model=SceneDnaResponse)
def get_my_scene_dna(current_user: CurrentUser, db: DbSession) -> SceneDnaResponse:
    """Canonical SceneDNA snapshot per UX Overhaul brief §3. Returns the
    5-layer schema (identity → signals → movement + freshness); returns a
    cold-start meter instead of a fabricated identity when signal is thin."""
    return build_scene_dna_response(db, current_user.id)


class SignalCorrectionRequest(BaseModel):
    action: str  # signal_less_like | signal_not_me | signal_confirmed
    reason: str | None = None


@router.post("/scene-dna/signals/{signal_name}/correction", status_code=status.HTTP_201_CREATED)
def submit_signal_correction(
    signal_name: str,
    payload: SignalCorrectionRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> dict:
    """Per SceneDNA brief §18 + §20. Records the user's teaching signal so
    "less like this" / "not quite me" ACTUALLY affects future recommendations
    (not just an analytics event). Weights come from SIGNAL_WEIGHTS in
    user_signals.py; downstream signal recomputation will pull this into
    negative_evidence for the affected signal."""
    from app.models.taste import UserSignal
    from app.services.user_signals import compute_user_signals

    signal = db.scalar(
        select(UserSignal).where(
            UserSignal.user_id == current_user.id,
            UserSignal.signal_name == signal_name,
        )
    )
    if signal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Signal not found")

    # For MVP: hard-suppress the signal by dropping its score toward zero.
    # A full loop would insert a signal_correction event that _collect_interactions
    # reads on the next recompute — captured under task #66 (unified interaction
    # events). For now, immediate suppression gives users the responsive feel
    # brief §20 demands ("every recommendation interaction should teach").
    if payload.action in ("signal_less_like", "signal_not_me"):
        from decimal import Decimal
        signal.score = Decimal("0")
        signal.confidence_tier = "fading"
        signal.trend = "fading"
        db.commit()
        # Also recompute signals so downstream reads reflect the correction.
        compute_user_signals(db, current_user.id)
    return {"ok": True, "action": payload.action, "signal_name": signal_name}


@router.get("/scene-dna/signals/{signal_name}")
def get_my_scene_dna_signal(signal_name: str, current_user: CurrentUser, db: DbSession) -> dict:
    """Per SceneDNA brief §18 + §19. Detail surface for one signal:
      - score + confidence + sample size + trend
      - positive_evidence (titles that DROVE the signal up, with metadata)
      - negative_evidence (titles user actively rejected in this vein)
      - "Explore this signal" personalized rec rail keyed to the signal
    """
    from app.models.content import ContentTitle
    from app.models.taste import UserSignal
    from app.services.user_signals import ensure_signals
    from uuid import UUID as _UUID

    ensure_signals(db, current_user.id)
    signal = db.scalar(
        select(UserSignal).where(
            UserSignal.user_id == current_user.id,
            UserSignal.signal_name == signal_name,
        )
    )
    if signal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Signal not found")

    def _load_titles(ids: list[str]) -> list[dict]:
        uuids: list = []
        for tid in ids[:12]:
            try:
                uuids.append(_UUID(str(tid)))
            except (ValueError, TypeError):
                continue
        if not uuids:
            return []
        rows = db.scalars(select(ContentTitle).where(ContentTitle.id.in_(uuids))).all()
        return [
            {
                "title_id": str(t.id),
                "title_name": t.title,
                "poster_url": t.poster_url,
                "content_type": t.content_type,
            }
            for t in rows
        ]

    # Personalized rec rail specifically for THIS signal — candidate pool is
    # filtered to titles carrying the signal's genre/attribute set so different
    # signals return different rails ("Prestige Drama" ≠ "Slow Burn" ≠
    # "Character Study"). Prior implementation used mode="perfect" which
    # returned the same top-scored titles for every signal.
    from app.services.recommendation_service import recommend_for_signal

    explore = recommend_for_signal(
        db,
        current_user.id,
        signal_name=signal.signal_name,
        limit=8,
    )
    return {
        "signal_type": signal.signal_type,
        "signal_name": signal.signal_name,
        "score": float(signal.score),
        "confidence_tier": signal.confidence_tier,
        "sample_size": signal.sample_size,
        "trend": signal.trend,
        "positive_evidence": _load_titles(signal.positive_evidence or []),
        "negative_evidence": _load_titles(signal.negative_evidence or []),
        "explore": [
            {
                "impression_id": r["impression_id"],
                "title_id": str(r["title"].id),
                "title_name": r["title"].title,
                "poster_url": r["title"].poster_url,
                "score": r["score"],
                "confidence": r["confidence"],
            }
            for r in explore
        ],
    }


def _ensure_profile(db: DbSession, user_id, email: str) -> UserProfile:
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user_id))
    if profile is not None:
        return profile
    profile = UserProfile(
        user_id=user_id,
        username=email.split("@", 1)[0][:32] or "seensnap_user",
        display_name=email.split("@", 1)[0],
        avatar_url=None,
        favorite_genres=[],
        bio=None,
        country_code="US",
    )
    db.add(profile)
    db.flush()
    return profile
