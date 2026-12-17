#!/usr/bin/env python3
"""IAM/DB-operator-only moderation queue. Mutations default to rollback/dry run."""
import argparse
import importlib
import json
import sys
from pathlib import Path
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import select
from app.db.session import SessionLocal
from app.models.social import Report
from app.services.moderation_operations import resolve_report, moderate_target, inspect_report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    queue = sub.add_parser("queue", help="List open report IDs, oldest first; no content or emails")
    queue.add_argument("--limit", type=int, default=50)
    inspect = sub.add_parser("inspect", help="Show the reported content for human review; keep output private")
    inspect.add_argument("--report", type=UUID, required=True)
    review = sub.add_parser("resolve", help="Resolve a reviewed report; dry run until --apply")
    review.add_argument("--report", type=UUID, required=True)
    review.add_argument("--action", choices=["remove", "suspend", "dismiss"], required=True)
    direct = sub.add_parser("target", help="Take action on content identified through support")
    direct.add_argument("--target-type", choices=["post", "comment", "story", "profile", "team", "team_activity", "list", "message"], required=True)
    direct.add_argument("--target-id", type=UUID, required=True)
    direct.add_argument("--action", choices=["remove", "suspend", "restore"], required=True)
    for command in (review, direct):
        command.add_argument("--operator", required=True, help="Your work identity; Cloud IAM authenticates execution")
        command.add_argument("--rationale", required=True, help="Policy/review outcome; don't copy private message bodies")
        command.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    # Register all foreign-key models, as the API's application does.
    for path in (Path(__file__).resolve().parents[1] / "app/models").glob("*.py"):
        importlib.import_module(f"app.models.{path.stem}")
    with SessionLocal() as db:
        if args.command == "inspect":
            try:
                print(json.dumps(inspect_report(db, args.report), indent=2))
            except ValueError as error:
                raise SystemExit(str(error)) from None
            return
        if args.command == "queue":
            rows = db.scalars(select(Report).where(Report.status == "open").order_by(Report.created_at).limit(max(1, min(args.limit, 100)))).all()
            print(json.dumps([{"id": str(r.id), "reason": r.reason,
                "created_at": r.created_at.isoformat(), "user_id": str(r.reported_user_id or ""),
                "post_id": str(r.feed_event_id or ""), "comment_id": str(r.comment_id or ""),
                "story_id": str(r.story_id or ""), "target_type": r.target_kind} for r in rows], indent=2))
            return
        try:
            values = {"action": args.action, "operator": args.operator, "rationale": args.rationale}
            if args.command == "resolve":
                audit = resolve_report(db, report_id=args.report, **values)
            else:
                audit = moderate_target(db, target_type=args.target_type, target_id=args.target_id, **values)
            db.flush()
            result = {"applied": args.apply, "action": audit.action,
                      "target_type": audit.target_type, "target_id": str(audit.target_id)}
            if args.apply:
                db.commit()
            else:
                db.rollback()
            print(json.dumps(result, indent=2))
        except ValueError as error:
            db.rollback()
            raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
