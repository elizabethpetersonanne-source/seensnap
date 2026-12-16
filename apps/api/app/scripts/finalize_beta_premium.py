"""Run in the API environment only after reviewing the public-launch cohort.

Default is read-only. Supply the explicit launch timestamp in UTC/with offset.
The apply invocation requires the count and fingerprint printed by the dry run.
No customer is charged; this only ends temporary nonfounder beta access.
"""
import argparse
from datetime import datetime, timezone
import json

from app.core.config import settings
from app.db.session import SessionLocal
from app.services.premium_launch import temporary_beta_grants, beta_finalization_preview, end_temporary_beta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--effective-at", required=True, help="Reviewed public-launch instant, e.g. 2027-01-15T15:00:00Z")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--expected-count", type=int)
    parser.add_argument("--expected-fingerprint")
    args = parser.parse_args()
    try:
        effective_at = datetime.fromisoformat(args.effective_at.replace("Z", "+00:00"))
        if effective_at.tzinfo is None:
            raise ValueError("Timezone required")
        effective_at = effective_at.astimezone(timezone.utc)
    except ValueError:
        parser.error("--effective-at must be a timestamp with UTC or a timezone offset.")
    if settings.beta_premium_auto_grant:
        parser.error("Set BETA_PREMIUM_AUTO_GRANT=false before finalizing beta access.")
    with SessionLocal() as db:
        grants = temporary_beta_grants(db, effective_at, lock=args.apply)
        preview = beta_finalization_preview(grants, effective_at)
        if args.apply:
            if args.expected_count != len(grants) or args.expected_fingerprint != preview["fingerprint"]:
                parser.error("The reviewed count/fingerprint is missing or changed. Run the dry run again; nothing changed.")
            end_temporary_beta(grants, effective_at=effective_at)
            db.commit()
        else:
            db.rollback()
        print(json.dumps({"mode": "applied" if args.apply else "read_only", **preview}, indent=2))


if __name__ == "__main__":
    main()
