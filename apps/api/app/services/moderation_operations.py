"""Private operator workflow. This module is not exposed by an HTTP route.

Database/IAM access authenticates the operator. The supplied operator label is
an audit identifier, not an authorization mechanism. Don't grant users DB access.
"""
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update

from app.models.social import (
    FeedComment, FeedEvent, ListShare, ModerationAction, Report, Team,
    TeamActivity, Watchlist,
)
from app.models.story import SocialStory
from app.models.user import User, UserProfile


def report_target(report: Report) -> tuple[str, UUID]:
    kind = report.target_kind
    if kind == "legacy":
        raise ValueError("Legacy report target is ambiguous. Inspect the report, then use an explicitly reviewed target or dismiss it; do not infer profile removal.")
    value = {"comment": report.comment_id, "story": report.story_id,
             "post": report.feed_event_id, "profile": report.reported_user_id}.get(kind)
    if value is not None:
        return kind, value
    raise ValueError("Reported content no longer exists; dismiss with an explanatory note.")


def inspect_report(db, report_id: UUID):
    """Return only the explicitly reported object to an authorized DB operator."""
    report = db.get(Report, report_id)
    if report is None:
        raise ValueError("Report not found")
    result = {"id": str(report.id), "status": report.status, "reason": report.reason,
              "notes": report.notes, "created_at": report.created_at.isoformat()}
    if report.target_kind == "legacy":
        # A reported comment may have been deleted while its parent post ID
        # remains. Show surviving context for human review without choosing a
        # new destructive target on the reporter's behalf.
        context = []
        for kind, model, target_id in (("comment", FeedComment, report.comment_id),
            ("story", SocialStory, report.story_id), ("post", FeedEvent, report.feed_event_id),
            ("profile", UserProfile, report.reported_user_id)):
            target = db.get(model, target_id) if target_id else None
            if target is None:
                continue
            content = (target.body if kind == "comment" else target.caption if kind == "story"
                       else target.payload if kind == "post" else
                       {"username": target.username, "display_name": target.display_name,
                        "bio": target.bio, "avatar_url": target.avatar_url})
            context.append({"type": kind, "id": str(target_id), "content": content})
        return {**result, "target_type": "legacy", "requires_explicit_target_review": True,
                "remaining_context": context}
    try:
        kind, target_id = report_target(report)
    except ValueError:
        return {**result, "content": "Target missing or legacy target requires explicit review"}
    model = {"comment": FeedComment, "story": SocialStory, "post": FeedEvent, "profile": UserProfile}[kind]
    target = db.get(model, target_id)
    if target is None:
        content = None
    elif kind == "profile":
        content = {"username": target.username, "display_name": target.display_name,
                   "bio": target.bio, "avatar_url": target.avatar_url}
    elif kind == "post":
        content = target.payload
    else:
        content = getattr(target, "body", None) if kind == "comment" else target.caption
    return {**result, "target_type": kind, "target_id": str(target_id), "content": content}


def _remove(db, kind: str, target_id: UUID) -> None:
    from app.services.media_assets import remove_owned_asset
    from app.models.messaging import Message
    models = {"post": FeedEvent, "comment": FeedComment, "story": SocialStory,
              "profile": UserProfile, "team": Team, "team_activity": TeamActivity,
              "list": Watchlist, "message": Message}
    if kind not in models:
        raise ValueError("Unsupported moderation target")
    if db.get(models[kind], target_id) is None:
        raise ValueError("Content no longer exists; review the report before dismissing it")
    if kind == "post":
        from app.services.social_feed import delete_feed_events
        delete_feed_events(db, [target_id])
    elif kind == "comment":
        db.execute(update(FeedComment).where(FeedComment.parent_comment_id == target_id).values(parent_comment_id=None))
        target = db.get(FeedComment, target_id)
        if target:
            db.delete(target)
    elif kind == "story":
        target = db.get(SocialStory, target_id)
        if target:
            db.delete(target)
    elif kind == "profile":
        target = db.get(UserProfile, target_id)
        if target:
            remove_owned_asset(db, target.avatar_url, owner_id=target_id)
            target.avatar_url = None
            target.bio = None
            target.display_name = "SeenSnap member"
            target.username = "member_" + target_id.hex
    elif kind == "team":
        target = db.get(Team, target_id)
        if target:
            remove_owned_asset(db, target.cover_image, team_id=target_id)
            target.cover_image = None
            target.name = "Watch Team"
            target.slug = "team-" + target_id.hex
            target.description = None
            target.icon = None
            target.visibility = "private"
    elif kind == "team_activity":
        target = db.get(TeamActivity, target_id)
        if target:
            # Keep timeline/reply relationships intact while removing the text.
            target.payload = {"text": "Removed for violating community guidelines.",
                              "comment": "Removed for violating community guidelines."}
    elif kind == "list":
        target = db.get(Watchlist, target_id)
        if target:
            target.name = "My list"
            target.description = None
            target.visibility = "private"
            db.execute(update(ListShare).where(ListShare.watchlist_id == target_id).values(revoked_at=datetime.now(timezone.utc)))
            from app.services.social_feed import delete_feed_events
            delete_feed_events(db, db.scalars(select(FeedEvent.id).where(FeedEvent.list_id == target_id)).all())
    elif kind == "message":
        target = db.get(Message, target_id)
        if target:
            target.text_body = "Removed for violating community guidelines."
            target.content_type = None
            target.content_id = None
            target.snapshot_json = None
            target.message_type = "text"
    else:
        raise ValueError("Unsupported moderation target")


def moderate_target(db, *, target_type: str, target_id: UUID, action: str,
                    operator: str, rationale: str, report_id: UUID | None = None):
    if not operator.strip() or len(operator) > 255 or not rationale.strip() or len(rationale) > 1000:
        raise ValueError("Supply an operator identifier and a concise review rationale")
    if action == "remove":
        _remove(db, target_type, target_id)
    elif action in {"suspend", "restore"} and target_type == "profile":
        user = db.get(User, target_id)
        if user is None or user.status not in {"active", "suspended"}:
            raise ValueError("Only existing active/suspended accounts can be changed")
        user.status = "suspended" if action == "suspend" else "active"
    elif action != "dismiss":
        raise ValueError("Unsupported moderation action")
    audit = ModerationAction(report_id=report_id, operator=operator.strip(), action=action,
                             target_type=target_type, target_id=target_id, rationale=rationale.strip())
    db.add(audit)
    return audit


def resolve_report(db, *, report_id: UUID, action: str, operator: str, rationale: str):
    report = db.scalar(select(Report).where(Report.id == report_id).with_for_update())
    if report is None:
        raise ValueError("Report not found")
    if report.status != "open":
        raise ValueError("Report is already resolved")
    if action == "dismiss":
        kind, target_id = "report", report.id
    elif action == "suspend":
        if report.reported_user_id is None:
            raise ValueError("No reported account remains to suspend")
        kind, target_id = "profile", report.reported_user_id
    elif action == "remove":
        kind, target_id = report_target(report)
    else:
        raise ValueError("Resolve with remove, suspend, or dismiss")
    audit = moderate_target(db, target_type=kind, target_id=target_id, action=action,
                            operator=operator, rationale=rationale, report_id=report.id)
    report.status = "dismissed" if action == "dismiss" else "resolved"
    report.resolved_at = datetime.now(timezone.utc)
    db.flush()
    return audit
