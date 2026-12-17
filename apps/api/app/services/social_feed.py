"""Social feed service — Social brief §5–§8 + §16 + §24–§32 + §55.

The Following feed reads FeedEvents from users the viewer follows, filtered by
visibility, block relationships, and dedup. Every post references canonical
source data (rating / list / title) rather than embedding — deletion of the
source cascades cleanly.

Post creation happens through this module too so we can enforce visibility +
block rules server-side (§57 — server determines actor identity).
"""
from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import and_, case, exists, func, or_, select
from sqlalchemy.orm import Session

from app.models.content import ContentTitle
from app.models.social import (
    Block,
    FeedComment,
    FeedEvent,
    FeedReaction,
    ListSave,
    ListShare,
    Rating,
    Report,
    UserFollow,
    Watchlist,
    WatchlistItem,
)
from app.models.user import User, UserProfile


# Social post types (Social brief §24 enumerated `post_type`). Enforced in
# the service layer since `event_type` on FeedEvent stays String() for
# backward compat with team-scoped events.
SOCIAL_POST_TYPES: set[str] = {
    "title_share",
    "rating_share",
    "review_share",
    "list_share",
    "list_publish",
    # Oct-19 fix: /feed/wall-posts creates event_type="wall_post" (the
    # Social-tab composer uses this for text + text-with-title posts).
    # They were being created but never surfaced in the Following feed
    # because the type wasn't in the allowed set.
    "wall_post",
    # Oct-27 spec SOC-01: deliberately published ranking changes
    # (NEW #N / ↑ #N / ↓ #N). Only emitted when the viewer explicitly
    # publishes a move; routine reshuffling does not create a post.
    "rank_change",
}

# Visibility levels for social posts. `team` is used only by team activity
# (existing rows). New social posts use `public` | `followers` | `private`.
SOCIAL_VISIBILITIES: set[str] = {"public", "followers", "private"}


def _visible_to_viewer_clause(viewer_user_id: UUID | None):
    """SQL condition — a viewer can see a FeedEvent when:
      - viewer IS the author (regardless of visibility), OR
      - visibility='public', OR
      - visibility='followers' AND viewer follows the author

    "Author always sees own post" subsumes the private-own case and also
    fixes 'followers' visibility for the author themselves (who does not
    follow themselves and would otherwise be blocked by the followers
    clause).

    Team-scoped events (visibility='team') are NEVER returned by the social
    feed — they belong to the team's own pulse.
    """
    from app.services.visibility import visible_list_clause
    list_ok = or_(FeedEvent.list_id.is_(None), exists().where(
        Watchlist.id == FeedEvent.list_id, visible_list_clause(viewer_user_id),
    ))
    social_only = and_(FeedEvent.team_id.is_(None), FeedEvent.visibility.in_(SOCIAL_VISIBILITIES), list_ok)
    if viewer_user_id is None:
        return and_(social_only, FeedEvent.visibility == "public")

    own_post = FeedEvent.actor_user_id == viewer_user_id
    followers_ok = and_(
        FeedEvent.visibility == "followers",
        exists().where(
            and_(
                UserFollow.follower_user_id == viewer_user_id,
                UserFollow.following_user_id == FeedEvent.actor_user_id,
            )
        ),
    )
    return and_(social_only, or_(own_post, FeedEvent.visibility == "public", followers_ok))


def require_social_post(db: Session, viewer_user_id: UUID | None, event_id: UUID) -> FeedEvent:
    from fastapi import HTTPException
    conditions = [FeedEvent.id == event_id, _visible_to_viewer_clause(viewer_user_id)]
    block = _block_exclusion_clause(viewer_user_id)
    if block is not None:
        conditions.append(block)
    event = db.scalar(select(FeedEvent).where(*conditions))
    if event is None:
        raise HTTPException(status_code=404, detail="This post is unavailable or no longer shared with you.")
    return event


def _block_exclusion_clause(viewer_user_id: UUID | None):
    """Exclude posts whose author has blocked the viewer OR whom the viewer
    has blocked (bidirectional invisibility per §23)."""
    if viewer_user_id is None:
        return None
    blocked_by_actor = exists().where(
        and_(
            Block.blocker_user_id == FeedEvent.actor_user_id,
            Block.blocked_user_id == viewer_user_id,
        )
    )
    blocked_actor = exists().where(
        and_(
            Block.blocker_user_id == viewer_user_id,
            Block.blocked_user_id == FeedEvent.actor_user_id,
        )
    )
    return and_(~blocked_by_actor, ~blocked_actor)


# ─── Post creation (Social brief §41 unified composer contract) ──────────────


def create_social_post(
    db: Session,
    author_user_id: UUID,
    *,
    post_type: str,
    title_id: UUID | None = None,
    rating_id: UUID | None = None,
    list_id: UUID | None = None,
    caption: str | None = None,
    visibility: str = "followers",
) -> FeedEvent:
    """Create a social post referencing canonical source data. Server enforces
    identity (author_user_id comes from the session, never the client per §57)
    and validates the type + visibility."""
    if post_type not in SOCIAL_POST_TYPES:
        raise ValueError(f"Unsupported social post_type: {post_type}")
    if visibility not in SOCIAL_VISIBILITIES:
        raise ValueError(f"Unsupported visibility: {visibility}")

    payload: dict[str, Any] = {}
    from app.services.content_moderation import check_text
    check_text(caption)
    if caption:
        payload["caption"] = caption.strip()[:500]

    # Snapshot minimal presentation state per §26 comment (some cached
    # snapshots ok for performance) so if the source is later deleted the
    # feed card can still show what existed when posted.
    if title_id is not None:
        title = db.scalar(select(ContentTitle).where(ContentTitle.id == title_id))
        if title is None:
            raise ValueError("title_id references a title that does not exist")
        payload["title_name_at_share"] = title.title
        payload["poster_url_at_share"] = title.poster_url
    if list_id is not None:
        watchlist = db.scalar(select(Watchlist).where(Watchlist.id == list_id))
        if watchlist is None or watchlist.owner_user_id != author_user_id:
            raise ValueError("list_id must reference a list you own")
        audiences = {"private": 0, "followers": 1, "public": 2}
        if audiences[visibility] > audiences.get(watchlist.visibility, 0):
            raise ValueError("The post audience cannot be wider than the list's audience. Update the list's settings first.")
        payload["list_name_at_share"] = watchlist.name
        # Ensure every list_share post is tappable — mint a public share
        # token if one doesn't already exist. Idempotent: reuses the
        # latest active token when present. Without this, feed viewers
        # would see the list card but have no route to open it.
        if watchlist.visibility != "private":
            _ensure_list_share_token(db, list_id=list_id, author_user_id=author_user_id)
    if rating_id is not None:
        rating = db.scalar(select(Rating).where(Rating.id == rating_id))
        if rating is None or rating.user_id != author_user_id:
            raise ValueError("rating_id must reference a rating you own")
        payload["rating_score_at_share"] = float(rating.score) if rating.score is not None else None

    event = FeedEvent(
        id=uuid4(),
        actor_user_id=author_user_id,
        team_id=None,
        content_title_id=title_id,
        event_type=post_type,
        source_type="social_post",
        source_id=None,
        visibility=visibility,
        rating_id=rating_id,
        list_id=list_id,
        payload=payload,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def _ensure_list_share_token(db: Session, *, list_id: UUID, author_user_id: UUID) -> str:
    """Return the active public share token for a list, minting a new one
    if none exists. Idempotent — safe to call from post-creation paths."""
    import secrets

    existing = db.scalar(
        select(ListShare)
        .where(
            ListShare.watchlist_id == list_id,
            ListShare.created_by_user_id == author_user_id,
            ListShare.revoked_at.is_(None),
        )
        .order_by(ListShare.created_at.desc())
    )
    if existing is not None:
        return existing.token

    token = secrets.token_urlsafe(24)
    share = ListShare(
        watchlist_id=list_id,
        created_by_user_id=author_user_id,
        token=token,
        visibility="link",
    )
    db.add(share)
    db.flush()
    return token


def delete_feed_events(db: Session, event_ids) -> None:
    """Remove publications and their engagement in the caller's transaction."""
    from sqlalchemy import delete, update
    ids = list(event_ids)
    if not ids:
        return
    comment_ids = select(FeedComment.id).where(FeedComment.event_id.in_(ids))
    db.execute(update(FeedComment).where(FeedComment.parent_comment_id.in_(comment_ids)).values(parent_comment_id=None))
    db.execute(delete(FeedReaction).where(FeedReaction.event_id.in_(ids)))
    db.execute(delete(FeedComment).where(FeedComment.event_id.in_(ids)))
    db.execute(delete(FeedEvent).where(FeedEvent.id.in_(ids)))


def delete_social_post(db: Session, viewer_user_id: UUID, event_id: UUID) -> None:
    """Only the author may delete a post (§58 authorization)."""
    event = db.scalar(select(FeedEvent).where(FeedEvent.id == event_id))
    if event is None:
        return
    if event.actor_user_id != viewer_user_id:
        raise PermissionError("Only the author may delete this post")
    delete_feed_events(db, [event_id])
    db.commit()


# ─── Feed queries (§27 feed-service abstraction, §28 pagination) ─────────────


def following_feed(
    db: Session,
    viewer_user_id: UUID,
    *,
    limit: int = 20,
    before_created_at: datetime | None = None,
    cursor: str | None = None,
) -> list[FeedEvent]:
    """SOC-01: three-bucket ranking.

    Order within the feed:
      1. Posts from followed users (incl. the viewer's own posts).
      2. Posts from non-followed users with reliable 90%+ person-match.
      3. Posts from non-followed users with reliable 80–89% match.

    Within each bucket, order by `created_at desc` + stable tie-break by
    `FeedEvent.id`. Visibility + block eligibility are enforced BEFORE
    ranking so a 90% match can't surface a private post.

    Pagination uses the same bucket/time/id ordering as the query.
    """
    from app.models.taste import CompatibilityScore

    following_ids = set(
        db.scalars(
            select(UserFollow.following_user_id).where(
                UserFollow.follower_user_id == viewer_user_id,
            )
        ).all()
    )
    following_ids.add(viewer_user_id)  # self-authored posts render too

    # Pull every stored compatibility score for the viewer and bucket
    # the counterparties. The score table stores pairs sorted by uuid
    # string, so the viewer can be either user_a or user_b.
    from sqlalchemy.orm import aliased
    from app.models.user import User
    user_a, user_b = aliased(User), aliased(User)
    compat_rows = db.execute(
        select(CompatibilityScore.user_a_id, CompatibilityScore.user_b_id, CompatibilityScore.compatibility)
        .join(user_a, user_a.id == CompatibilityScore.user_a_id)
        .join(user_b, user_b.id == CompatibilityScore.user_b_id)
        .where(CompatibilityScore.user_a_version == user_a.taste_version,
            CompatibilityScore.user_b_version == user_b.taste_version,
            CompatibilityScore.rated_count_a >= 5, CompatibilityScore.rated_count_b >= 5,
            CompatibilityScore.updated_at > datetime.now(timezone.utc) - timedelta(hours=12),
            or_(
                CompatibilityScore.user_a_id == viewer_user_id,
                CompatibilityScore.user_b_id == viewer_user_id,
            )
        )
    ).all()
    bucket90_ids: set[UUID] = set()
    bucket80_ids: set[UUID] = set()
    for a, b, c in compat_rows:
        other = b if a == viewer_user_id else a
        if other in following_ids:
            continue  # followed users are always Bucket 1
        if c is None:
            continue
        if c >= 90:
            bucket90_ids.add(other)
        elif c >= 80:
            bucket80_ids.add(other)

    allowed_actor_ids = following_ids | bucket90_ids | bucket80_ids
    if not allowed_actor_ids:
        return []

    conds = [
        FeedEvent.actor_user_id.in_(allowed_actor_ids),
        FeedEvent.event_type.in_(SOCIAL_POST_TYPES),
        _visible_to_viewer_clause(viewer_user_id),
    ]
    block_clause = _block_exclusion_clause(viewer_user_id)
    if block_clause is not None:
        conds.append(block_clause)
    if before_created_at is not None:
        conds.append(FeedEvent.created_at < before_created_at)

    bucket = case((FeedEvent.actor_user_id.in_(following_ids), 0),
                  (FeedEvent.actor_user_id.in_(bucket90_ids), 1), else_=2)
    if cursor:
        group, at, event_id = decode_feed_cursor(cursor)
        conds.append(or_(bucket > group, and_(bucket == group, or_(
            FeedEvent.created_at < at,
            and_(FeedEvent.created_at == at, FeedEvent.id > event_id),
        ))))
    rows = db.execute(select(FeedEvent, bucket.label("feed_bucket"))
                      .where(and_(*conds))
                      .order_by(bucket, FeedEvent.created_at.desc(), FeedEvent.id)
                      .limit(limit)).all()
    for event, group in rows:
        event._feed_bucket = group
    return [event for event, _ in rows]


def encode_feed_cursor(event: FeedEvent) -> str:
    from base64 import urlsafe_b64encode
    import json
    payload = [1, event._feed_bucket, event.created_at.isoformat(), str(event.id)]
    return "v1." + urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")


def decode_feed_cursor(cursor: str):
    from base64 import urlsafe_b64decode
    import json
    from fastapi import HTTPException
    try:
        if not cursor.startswith("v1.") or len(cursor) > 512:
            raise ValueError()
        raw = cursor[3:]
        version, group, at, event_id = json.loads(urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
        if version != 1 or group not in (0, 1, 2):
            raise ValueError()
        at = datetime.fromisoformat(at)
        if at.tzinfo is None:
            at = at.replace(tzinfo=timezone.utc)
        return group, at, UUID(event_id)
    except (ValueError, TypeError, KeyError, UnicodeError):
        raise HTTPException(status_code=400, detail="Invalid feed cursor. Refresh the feed.")


def user_activity_feed(
    db: Session,
    profile_user_id: UUID,
    viewer_user_id: UUID | None,
    *,
    limit: int = 30,
) -> list[FeedEvent]:
    """Public / follower-visible posts on a user's profile Activity tab
    (§70). Enforces the same visibility + block rules as the following feed
    but scoped to a single author."""
    conds = [
        FeedEvent.actor_user_id == profile_user_id,
        FeedEvent.event_type.in_(SOCIAL_POST_TYPES),
        _visible_to_viewer_clause(viewer_user_id),
    ]
    block_clause = _block_exclusion_clause(viewer_user_id)
    if block_clause is not None:
        conds.append(block_clause)
    return list(
        db.scalars(
            select(FeedEvent)
            .where(and_(*conds))
            .order_by(FeedEvent.created_at.desc())
            .limit(limit)
        ).all()
    )


# ─── Engagement (§33 likes, §34 comments) ────────────────────────────────────


def toggle_like(db: Session, viewer_user_id: UUID, event_id: UUID) -> bool:
    """Idempotent toggle — returns the new liked state. Uses FeedReaction
    with reaction='like'. On the like transition, fires a notification to
    the post author (dedup by (liker, post) so a rapid unlike/relike doesn't
    spam)."""
    from app.services.notifications import notify_social_like
    require_social_post(db, viewer_user_id, event_id)

    existing = db.scalar(
        select(FeedReaction).where(
            FeedReaction.event_id == event_id,
            FeedReaction.user_id == viewer_user_id,
            FeedReaction.reaction == "like",
        )
    )
    if existing is not None:
        db.delete(existing)
        db.commit()
        return False
    db.add(
        FeedReaction(
            event_id=event_id,
            user_id=viewer_user_id,
            reaction="like",
        )
    )
    # Notify post author. Runs after the reaction insert so the author's
    # notification badge count reflects the new state.
    event = db.scalar(select(FeedEvent).where(FeedEvent.id == event_id))
    liker = db.scalar(select(User).where(User.id == viewer_user_id))
    if event is not None and liker is not None:
        title = None
        if event.content_title_id is not None:
            title = db.scalar(
                select(ContentTitle).where(ContentTitle.id == event.content_title_id)
            )
        summary = (title.title if title else None) or (event.payload or {}).get("caption")
        notify_social_like(
            db,
            liker=liker,
            post_author_id=event.actor_user_id,
            post_id=event.id,
            post_summary=summary,
            is_demo=liker.is_demo,
        )
    db.commit()
    return True


def list_comments(db: Session, event_id: UUID, *, limit: int = 100) -> list[FeedComment]:
    return list(
        db.scalars(
            select(FeedComment)
            .where(FeedComment.event_id == event_id)
            .order_by(FeedComment.created_at.asc())
            .limit(limit)
        ).all()
    )


def create_comment(
    db: Session, viewer_user_id: UUID, event_id: UUID, body: str
) -> FeedComment:
    """Insert a new comment + notify the post author (not deduped — every
    fresh comment is a fresh notification per §45)."""
    from app.services.notifications import notify_social_comment
    require_social_post(db, viewer_user_id, event_id)

    from app.services.content_moderation import check_text
    check_text(body)
    body = (body or "").strip()
    if not body:
        raise ValueError("Comment body may not be empty")
    if len(body) > 500:
        body = body[:500]
    comment = FeedComment(
        event_id=event_id,
        user_id=viewer_user_id,
        parent_comment_id=None,
        body=body,
    )
    db.add(comment)
    db.flush()

    event = db.scalar(select(FeedEvent).where(FeedEvent.id == event_id))
    commenter = db.scalar(select(User).where(User.id == viewer_user_id))
    if event is not None and commenter is not None:
        notify_social_comment(
            db,
            commenter=commenter,
            post_author_id=event.actor_user_id,
            post_id=event.id,
            comment_id=comment.id,
            excerpt=body,
            is_demo=commenter.is_demo,
        )
    db.commit()
    db.refresh(comment)
    return comment


def delete_comment(db: Session, viewer_user_id: UUID, comment_id: UUID) -> None:
    comment = db.scalar(select(FeedComment).where(FeedComment.id == comment_id))
    if comment is None:
        return
    if comment.user_id != viewer_user_id:
        raise PermissionError("Only the author may delete this comment")
    db.delete(comment)
    db.commit()


# ─── Blocks + reports (§23, §52) ─────────────────────────────────────────────


def toggle_block(db: Session, blocker_id: UUID, blocked_id: UUID) -> bool:
    """Returns the new blocked state. Blocking supersedes follow — removes
    any active UserFollow rows in either direction."""
    if blocker_id == blocked_id:
        raise ValueError("You cannot block yourself")
    existing = db.scalar(
        select(Block).where(
            Block.blocker_user_id == blocker_id,
            Block.blocked_user_id == blocked_id,
        )
    )
    if existing is not None:
        db.delete(existing)
        db.commit()
        return False
    # Remove the follow relationships so blocked users disappear cleanly.
    from sqlalchemy import delete as sa_delete

    db.execute(
        sa_delete(UserFollow).where(
            or_(
                and_(
                    UserFollow.follower_user_id == blocker_id,
                    UserFollow.following_user_id == blocked_id,
                ),
                and_(
                    UserFollow.follower_user_id == blocked_id,
                    UserFollow.following_user_id == blocker_id,
                ),
            )
        )
    )
    db.add(
        Block(
            blocker_user_id=blocker_id,
            blocked_user_id=blocked_id,
        )
    )
    db.commit()
    return True


def create_report(
    db: Session,
    reporter_id: UUID,
    *,
    reason: str,
    reported_user_id: UUID | None = None,
    feed_event_id: UUID | None = None,
    comment_id: UUID | None = None,
    story_id: UUID | None = None,
    notes: str | None = None,
) -> Report:
    valid_reasons = {"harassment", "hate", "spam", "inappropriate", "impersonation", "other"}
    if reason not in valid_reasons:
        raise ValueError(f"Unsupported report reason: {reason}")
    if reported_user_id is None and feed_event_id is None and comment_id is None and story_id is None:
        raise ValueError("Report must target a user, post, comment, or story")
    if story_id is not None and (feed_event_id is not None or comment_id is not None):
        raise ValueError("Report one item at a time")
    author = None
    if comment_id is not None:
        comment = db.get(FeedComment, comment_id)
        if comment is None or (feed_event_id and comment.event_id != feed_event_id):
            raise ValueError("Comment not found")
        feed_event_id = comment.event_id
        author = comment.user_id
    if feed_event_id is not None:
        # Includes team visibility and membership checks for legacy feed posts.
        from app.services.feed import require_event_access
        event = db.get(FeedEvent, feed_event_id)
        if event is None:
            raise ValueError("Post not found")
        require_event_access(db, event, reporter_id)
        author = author or event.actor_user_id
    if story_id is not None:
        from app.models.story import SocialStory
        from app.services.visibility import visible_profile_clause
        story = db.scalar(select(SocialStory).where(
            SocialStory.id == story_id,
            visible_profile_clause(SocialStory.user_id, reporter_id),
            or_(SocialStory.user_id == reporter_id, exists().where(
                UserFollow.follower_user_id == reporter_id,
                UserFollow.following_user_id == SocialStory.user_id,
            )),
        ))
        if story is None:
            raise ValueError("Story not found")
        author = story.user_id
    if author is not None:
        if reported_user_id is not None and author != reported_user_id:
            raise ValueError("Report author does not match this content")
        reported_user_id = author
    if reported_user_id is not None and db.get(User, reported_user_id) is None:
        raise ValueError("User not found")
    # A retry must not generate duplicate moderation work. Notes are retained
    # from the first report; reporters can add context through support.
    target_kind = "comment" if comment_id else "story" if story_id else "post" if feed_event_id else "profile"
    existing = db.scalar(select(Report).where(
        Report.reporter_user_id == reporter_id, Report.status == "open",
        Report.target_kind == target_kind,
        Report.reported_user_id == reported_user_id,
        Report.feed_event_id == feed_event_id, Report.comment_id == comment_id,
        Report.story_id == story_id,
    ))
    if existing is not None:
        return existing
    recent = db.scalar(select(func.count(Report.id)).where(
        Report.reporter_user_id == reporter_id,
        Report.created_at >= datetime.now(timezone.utc) - timedelta(hours=1),
    )) or 0
    if recent >= 30:
        from fastapi import HTTPException
        raise HTTPException(429, detail="Too many reports in a short time. For urgent concerns contact support@seensnap.com.")
    report = Report(
        reporter_user_id=reporter_id,
        reported_user_id=reported_user_id,
        feed_event_id=feed_event_id,
        comment_id=comment_id,
        story_id=story_id,
        target_kind=target_kind,
        reason=reason,
        notes=(notes or "")[:1000] or None,
        status="open",
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


# ─── User search (§19) ───────────────────────────────────────────────────────


def search_users(
    db: Session,
    query: str,
    *,
    viewer_user_id: UUID | None = None,
    limit: int = 20,
    include_demo: bool = False,
) -> list[UserProfile]:
    """Search by display_name or username. Excludes blocked users + the
    viewer themselves. Case-insensitive contains matching.

    Per Social brief §4 + §73 no-fake-data rule: demo/seed accounts are
    filtered out unless the caller explicitly opts in (dev tools / test
    fixtures). Prevents "Demo Reactor 001" and other seeded users from
    appearing in production user search results."""
    q = (query or "").strip()
    if len(q) < 2:
        return []
    like = f"%{q.lower()}%"
    query_obj = (
        select(UserProfile)
        .join(User, User.id == UserProfile.user_id)
        .where(
            or_(
                UserProfile.display_name.ilike(like),
                UserProfile.username.ilike(like),
            )
        )
    )
    if not include_demo:
        query_obj = query_obj.where(User.is_demo.is_(False))
    rows = db.scalars(query_obj.limit(limit * 2)).all()

    # Filter blocks + self out post-query (small pool; simpler than adding a
    # NOT EXISTS join for a search endpoint).
    if viewer_user_id is not None:
        blocked_pairs = db.scalars(
            select(Block.blocked_user_id).where(Block.blocker_user_id == viewer_user_id)
        ).all()
        blocked_by = db.scalars(
            select(Block.blocker_user_id).where(Block.blocked_user_id == viewer_user_id)
        ).all()
        excluded = set(blocked_pairs) | set(blocked_by) | {viewer_user_id}
        rows = [r for r in rows if r.user_id not in excluded]
    return rows[:limit]


# ─── Hydration helpers (§84 normalized feed object contract) ─────────────────


def hydrate_feed_event(
    db: Session,
    event: FeedEvent,
    viewer_user_id: UUID | None,
) -> dict:
    """One post → complete dict the client can render directly. Batched
    variant should be preferred for N > 1 (avoids N+1); this is fine for
    single-post detail lookups."""
    from app.models.social import FeedComment as FC

    author_profile = db.scalar(
        select(UserProfile).where(UserProfile.user_id == event.actor_user_id)
    )
    title = None
    if event.content_title_id is not None:
        title = db.scalar(select(ContentTitle).where(ContentTitle.id == event.content_title_id))
    rating = None
    if event.rating_id is not None:
        rating = db.scalar(select(Rating).where(Rating.id == event.rating_id))
    watchlist = None
    list_items_preview: list[dict] = []
    list_share_token: str | None = None
    # Sep-22 brief §12: derive the displayed title count from the
    # actual authorized list total, INDEPENDENT of the five-poster
    # preview limit. Previously `item_count` was `len(preview_rows)`
    # capped at 5, so a 23-title list rendered "5 picks" in the feed.
    list_actual_total = 0
    if event.list_id is not None:
        watchlist = db.scalar(select(Watchlist).where(Watchlist.id == event.list_id))
        from app.services.visibility import can_view_list
        if watchlist is not None and not can_view_list(db, watchlist.id, viewer_user_id):
            watchlist = None
        if watchlist is not None:
            list_actual_total = int(db.scalar(
                select(func.count(WatchlistItem.id)).where(WatchlistItem.watchlist_id == watchlist.id)
            ) or 0)
            preview_rows = db.execute(
                select(WatchlistItem, ContentTitle)
                .join(ContentTitle, ContentTitle.id == WatchlistItem.content_title_id)
                .where(WatchlistItem.watchlist_id == watchlist.id)
                .order_by(WatchlistItem.created_at.desc())
                .limit(5)
            ).all()
            for _, t in preview_rows:
                if t is None:
                    continue
                list_items_preview.append({
                    "title_id": str(t.id),
                    "title_name": t.title,
                    "poster_url": t.poster_url,
                })
            # Read the current public share token so the feed card can
            # link viewers to /lists/{token}. Only latest non-revoked
            # token is used.
            share_row = db.scalar(
                select(ListShare)
                .where(
                    ListShare.watchlist_id == watchlist.id,
                    ListShare.revoked_at.is_(None),
                )
                .order_by(ListShare.created_at.desc())
            )
            if share_row is not None:
                list_share_token = share_row.token

    from sqlalchemy import func as sqlfunc

    like_count = int(
        db.scalar(
            select(sqlfunc.count(FeedReaction.id)).where(
                FeedReaction.event_id == event.id,
                FeedReaction.reaction == "like",
            )
        )
        or 0
    )
    comment_count = int(
        db.scalar(
            select(sqlfunc.count(FC.id)).where(FC.event_id == event.id)
        )
        or 0
    )
    viewer_liked = False
    viewer_following_author = False
    if viewer_user_id is not None:
        viewer_liked = (
            db.scalar(
                select(FeedReaction.id).where(
                    FeedReaction.event_id == event.id,
                    FeedReaction.user_id == viewer_user_id,
                    FeedReaction.reaction == "like",
                )
            )
            is not None
        )
        viewer_following_author = (
            db.scalar(
                select(UserFollow.id).where(
                    UserFollow.follower_user_id == viewer_user_id,
                    UserFollow.following_user_id == event.actor_user_id,
                )
            )
            is not None
        )

    return {
        "id": str(event.id),
        "post_type": event.event_type,
        "visibility": event.visibility,
        "caption": (event.payload or {}).get("caption") if isinstance(event.payload, dict) else None,
        "created_at": event.created_at.isoformat(),
        "author": {
            "user_id": str(event.actor_user_id),
            "display_name": author_profile.display_name if author_profile else None,
            "username": author_profile.username if author_profile else None,
            "avatar_url": author_profile.avatar_url if author_profile else None,
        },
        "title": {
            "id": str(title.id),
            "title": title.title,
            "content_type": title.content_type,
            "poster_url": title.poster_url,
            "backdrop_url": title.backdrop_url,
        } if title else None,
        "rating": {
            "id": str(rating.id),
            "score": float(rating.score) if rating.score is not None else None,
        } if rating else None,
        "list": {
            "id": str(watchlist.id),
            "name": watchlist.name,
            "description": watchlist.description,
            "item_count": list_actual_total,
            "preview": list_items_preview,
            "share_token": list_share_token,
        } if watchlist else None,
        "engagement": {
            "like_count": like_count,
            "comment_count": comment_count,
        },
        "viewer_state": {
            "liked": viewer_liked,
            "following_author": viewer_following_author,
            "is_author": viewer_user_id == event.actor_user_id if viewer_user_id else False,
        },
        # Oct-27 SOC-01: rank_change posts carry previous_rank + new_rank
        # in payload. Keep the historical snapshot — do not recompute
        # from the author's current ranking.
        "rank_change": _rank_change_payload(event),
    }


def _rank_change_payload(event: FeedEvent) -> dict | None:
    if event.event_type != "rank_change":
        return None
    p = event.payload if isinstance(event.payload, dict) else {}
    prev = p.get("previous_rank")
    nxt = p.get("new_rank")
    prev_int = int(prev) if isinstance(prev, (int, float)) else None
    nxt_int = int(nxt) if isinstance(nxt, (int, float)) else None
    label = None
    direction: str | None = None
    accessible: str | None = None
    if nxt_int is not None:
        if prev_int is None:
            label = f"NEW #{nxt_int}"
            direction = "new"
            accessible = f"New in ranked favorites at number {nxt_int}"
        elif prev_int > nxt_int:
            label = f"↑ #{nxt_int}"
            direction = "up"
            accessible = f"Moved up to number {nxt_int}"
        elif prev_int < nxt_int:
            label = f"↓ #{nxt_int}"
            direction = "down"
            accessible = f"Moved down to number {nxt_int}"
        else:
            # Same rank — the author shouldn't be able to publish this
            # per the write path, but render honestly if it slipped
            # through.
            label = f"#{nxt_int}"
            direction = "same"
            accessible = f"Stayed at number {nxt_int}"
    return {
        "previous_rank": prev_int,
        "new_rank": nxt_int,
        "label": label,
        "direction": direction,
        "accessibility_label": accessible,
    }
