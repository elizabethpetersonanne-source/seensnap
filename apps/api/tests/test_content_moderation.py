from datetime import datetime, timedelta, timezone
from io import BytesIO
from uuid import uuid4

import pytest
from fastapi import HTTPException, UploadFile
from PIL import Image
from sqlalchemy import func, select

from app.api.routes.me import upload_avatar, patch_me
from app.api.routes.social import ReportCreateRequest, block_user_idempotently
from app.core.config import settings
from app.models.content import ContentTitle
from app.models.social import FeedComment, FeedEvent, ModerationAction, Report, UserFollow
from app.models.story import SocialStory
from app.models.team_state import MediaAsset
from app.models.user import User, UserProfile
from app.schemas.user import ProfileUpdateRequest
from app.services import content_moderation as moderation
from app.services.media_assets import sanitized_image, store_image
from app.services.moderation_operations import resolve_report, report_target, moderate_target, inspect_report
from app.services.social_feed import create_report, create_social_post


def image_file():
    output = BytesIO()
    photo = Image.new("RGB", (1500, 900), "navy")
    exif = Image.Exif()
    exif[270] = "Private camera metadata"
    photo.save(output, format="JPEG", exif=exif)
    output.seek(0)
    return output


@pytest.fixture
def people(db):
    for model in (SocialStory, Report, ModerationAction, MediaAsset):
        model.__table__.create(db.bind, checkfirst=True)
    users = [User(id=uuid4(), email=f"{uuid4()}@example.invalid", auth_provider="test") for _ in range(3)]
    db.add_all(users)
    db.flush()
    db.add_all([UserProfile(user_id=u.id, username=u.id.hex, display_name="Member") for u in users])
    db.commit()
    return users


@pytest.mark.parametrize("text", [
    "I will kill you", "k\u200bill yourself", "ＫＩＬＬ　ＹＯＵＲＳＥＬＦ",
    "Exterminate all muslims", "trade underage nudes", "n1gg3r",
    "https://spam.invalid " * 6,
])
def test_local_filter_rejects_clear_abuse_and_spam(text):
    with pytest.raises(HTTPException) as error:
        moderation.check_text(text)
    assert error.value.status_code == 422


@pytest.mark.parametrize("text", [
    "Kill Bill is a great film", "Black comedy, police dramas and serial killers",
    "A gay coming-of-age film", "The documentary discusses racism and violence.",
])
def test_local_filter_preserves_normal_movie_discussion(text):
    moderation.check_text(text)


def safe_response(**overrides):
    return {"responses": [{"safeSearchAnnotation": {
        "adult": "VERY_UNLIKELY", "violence": "UNLIKELY", "racy": "POSSIBLE", **overrides,
    }}]}


def test_photo_consent_and_configuration_fail_before_provider(monkeypatch):
    def forbidden(_):
        raise AssertionError("Provider must not be called")
    monkeypatch.setattr(moderation, "_vision_response", forbidden)
    monkeypatch.setattr(settings, "moderation_image_provider", "vision")
    with pytest.raises(HTTPException) as error:
        moderation.check_image(b"image", consent=False)
    assert error.value.status_code == 422
    monkeypatch.setattr(settings, "moderation_image_provider", "")
    with pytest.raises(HTTPException) as error:
        moderation.check_image(b"image", consent=True)
    assert error.value.status_code == 503


@pytest.mark.parametrize("response,code", [
    (safe_response(adult="LIKELY"), 422), (safe_response(violence="VERY_LIKELY"), 422),
    (safe_response(racy="VERY_LIKELY"), 422), (safe_response(adult="UNKNOWN"), 503),
    ({"responses": [{"error": {"message": "secret provider diagnostics"}}]}, 503), ({}, 503),
])
def test_photo_rejects_unsafe_or_unverifiable_verdict(monkeypatch, response, code):
    monkeypatch.setattr(settings, "moderation_image_provider", "vision")
    monkeypatch.setattr(moderation, "_vision_response", lambda _: response)
    with pytest.raises(HTTPException) as error:
        moderation.check_image(b"image", consent=True)
    assert error.value.status_code == code
    assert "secret provider" not in error.value.detail


def test_photo_is_sanitized_and_checked_before_persistence(db, people, monkeypatch):
    owner = people[0]
    monkeypatch.setattr(settings, "moderation_image_provider", "vision")
    checked = []
    def approve(data):
        assert not db.in_transaction(), "Provider must not hold an API database connection"
        photo = Image.open(BytesIO(data))
        assert max(photo.size) <= 768 and not photo.getexif()
        checked.append(data)
        return safe_response()
    monkeypatch.setattr(moderation, "_vision_response", approve)
    result = upload_avatar(None, owner, db, UploadFile(file=image_file()), safety_review_consent=True)
    assert result.avatar_url and len(checked) == 1
    assert db.scalar(select(func.count(MediaAsset.id))) == 1
    old_url = result.avatar_url
    monkeypatch.setattr(moderation, "_vision_response", lambda _: safe_response(adult="LIKELY"))
    with pytest.raises(HTTPException):
        upload_avatar(None, owner, db, UploadFile(file=image_file()), safety_review_consent=True)
    assert db.get(UserProfile, owner.id).avatar_url == old_url
    assert db.scalar(select(func.count(MediaAsset.id))) == 1


def test_public_photo_cannot_bypass_review_via_url_or_storage(db, people):
    owner = people[0]
    with pytest.raises(HTTPException):
        patch_me(ProfileUpdateRequest(avatar_url="https://unreviewed.invalid/photo.jpg"), owner, db)
    with pytest.raises(HTTPException):
        store_image(db, owner.id, image_file(), "avatar")


def test_abusive_post_is_not_created(db, people):
    with pytest.raises(HTTPException):
        create_social_post(db, people[0].id, post_type="title_share", caption="I will kill you")
    assert db.scalar(select(func.count(FeedEvent.id))) == 0


def test_installed_build_report_targets_translate_without_silent_drop():
    target = uuid4()
    result = ReportCreateRequest.model_validate({"target_type": "post", "target_id": str(target), "reason": "spam"})
    assert result.feed_event_id == target
    with pytest.raises(ValueError):
        ReportCreateRequest.model_validate({"target_type": "post", "target_id": str(target), "feed_event_id": str(uuid4()), "reason": "spam"})


def test_reports_validate_visibility_author_and_deduplicate(db, people):
    owner, viewer, outsider = people
    post = create_social_post(db, owner.id, post_type="title_share", caption="Hello", visibility="private")
    with pytest.raises(HTTPException):
        create_report(db, viewer.id, feed_event_id=post.id, reason="spam")
    post.visibility = "public"
    db.commit()
    with pytest.raises(ValueError, match="author"):
        create_report(db, viewer.id, feed_event_id=post.id, reported_user_id=outsider.id, reason="spam")
    report = create_report(db, viewer.id, feed_event_id=post.id, reason="spam")
    retry = create_report(db, viewer.id, feed_event_id=post.id, reason="spam")
    assert report.id == retry.id and report.reported_user_id == owner.id


def test_story_report_and_resolution_keep_audit_and_other_content(db, people):
    owner, viewer, outsider = people
    title = ContentTitle(tmdb_id=271, content_type="movie", title="Film")
    db.add(title)
    db.flush()
    story = SocialStory(user_id=owner.id, content_title_id=title.id, caption="Reported text",
                        expires_at=datetime.now(timezone.utc) + timedelta(hours=1))
    db.add(story)
    db.add(UserFollow(follower_user_id=viewer.id, following_user_id=owner.id))
    db.commit()
    with pytest.raises(ValueError, match="Story not found"):
        create_report(db, outsider.id, story_id=story.id, reason="inappropriate")
    report = create_report(db, viewer.id, story_id=story.id, reason="inappropriate")
    assert inspect_report(db, report.id)["content"] == "Reported text"
    story_id = story.id
    audit = resolve_report(db, report_id=report.id, action="remove", operator="reviewer", rationale="Reviewed policy violation")
    db.commit()
    assert db.get(SocialStory, story_id) is None
    assert db.get(User, owner.id) and db.get(ContentTitle, title.id)
    assert audit.target_id == story_id and audit.target_type == "story"
    assert report.status == "resolved"


def test_operator_dry_run_rollback_and_suspension_are_audited(db, people):
    owner, viewer, _ = people
    report = create_report(db, viewer.id, reported_user_id=owner.id, reason="harassment")
    report_id, owner_id = report.id, owner.id
    resolve_report(db, report_id=report_id, action="suspend", operator="reviewer", rationale="Repeated abuse")
    db.rollback()
    assert db.get(User, owner_id).status == "active"
    assert db.get(Report, report_id).status == "open"
    assert db.scalar(select(func.count(ModerationAction.id))) == 0
    resolve_report(db, report_id=report_id, action="suspend", operator="reviewer", rationale="Repeated abuse")
    db.commit()
    assert db.get(User, owner_id).status == "suspended"
    assert db.scalar(select(func.count(ModerationAction.id))) == 1
    moderate_target(db, target_type="profile", target_id=owner_id, action="restore", operator="reviewer", rationale="Appeal approved")
    db.commit()
    assert db.get(User, owner_id).status == "active"


def test_removed_target_never_falls_back_to_removing_profile():
    report = Report(target_kind="post", feed_event_id=None, reported_user_id=uuid4())
    with pytest.raises(ValueError, match="no longer exists"):
        report_target(report)


def test_old_api_reports_after_migration_keep_content_target_without_profile_fallback(db, people):
    from sqlalchemy import bindparam, text
    from sqlalchemy.dialects.postgresql import UUID
    owner, viewer, _ = people
    post = create_social_post(db, owner.id, post_type="title_share", caption="Legacy report", visibility="public")
    report_id = uuid4()
    # Deliberately omit target_kind, as the still-serving old API does after
    # a candidate rollout has migrated the shared database.
    statement = text("INSERT INTO reports (id, reporter_user_id, reported_user_id, feed_event_id, reason, status) VALUES (:id, :reporter, :owner, :post, 'spam', 'open')")
    statement = statement.bindparams(*(bindparam(name, type_=UUID(as_uuid=True)) for name in ("id", "reporter", "owner", "post")))
    db.execute(statement, {"id": report_id, "reporter": viewer.id, "owner": owner.id, "post": post.id})
    db.commit()
    report = db.get(Report, report_id)
    assert report.target_kind == "legacy"
    with pytest.raises(ValueError, match="ambiguous"):
        report_target(report)
    review = inspect_report(db, report_id)
    assert review["requires_explicit_target_review"]
    assert review["remaining_context"][0]["id"] == str(post.id)
    current = create_report(db, viewer.id, feed_event_id=post.id, reason="spam")
    assert current.id != report.id and current.target_kind == "post"
    report.feed_event_id = None
    db.commit()
    with pytest.raises(ValueError, match="ambiguous"):
        resolve_report(db, report_id=report_id, action="remove", operator="reviewer", rationale="Review after old content disappeared")
    assert db.get(UserProfile, owner.id).display_name == "Member"


def test_ambiguous_legacy_user_report_needs_explicit_target_review():
    report = Report(target_kind="legacy", reported_user_id=uuid4())
    with pytest.raises(ValueError, match="do not infer profile"):
        report_target(report)


def test_retrying_block_cannot_unblock_the_person(db, people):
    from app.models.social import Block
    actor, target, _ = people
    assert block_user_idempotently(target.id, actor, db) == {"blocked": True}
    assert block_user_idempotently(target.id, actor, db) == {"blocked": True}
    assert db.scalar(select(func.count(Block.id))) == 1


def test_photo_provider_receives_only_sanitized_image_and_safety_feature(monkeypatch):
    import google.auth
    import base64
    from types import SimpleNamespace
    calls = []
    credentials = SimpleNamespace(token="fixture-token", refresh=lambda request: None)
    monkeypatch.setattr(google.auth, "default", lambda **kwargs: (credentials, "test-project"))
    monkeypatch.setattr(settings, "moderation_image_project", "review-project")
    def post(url, **kwargs):
        calls.append((url, kwargs))
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: safe_response())
    monkeypatch.setattr(moderation.httpx, "post", post)
    clean = sanitized_image(image_file())
    moderation._vision_response(clean)
    url, request = calls[0]
    assert url == "https://vision.googleapis.com/v1/images:annotate"
    payload = request["json"]["requests"][0]
    assert set(payload) == {"image", "features"}
    assert payload["features"] == [{"type": "SAFE_SEARCH_DETECTION"}]
    assert base64.b64decode(payload["image"]["content"]) == clean
    assert request["headers"]["x-goog-user-project"] == "review-project"


def test_oauth_profile_names_use_safe_fallback_without_blocking_login():
    from app.services.auth import _safe_profile_name
    assert _safe_profile_name("I will kill you") == "SeenSnap member"
    assert _safe_profile_name("Film fan") == "Film fan"
