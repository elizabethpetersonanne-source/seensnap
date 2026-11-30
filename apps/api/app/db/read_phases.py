"""Transaction boundaries for read endpoints that warm public catalog metadata."""
from sqlalchemy.orm import Session


def finish_read_phase(db: Session) -> None:
    """Persist catalog work and return the connection before external I/O.

    Only use in explicitly phased read workflows, never in an atomic user
    mutation. Retaining loaded attributes avoids checking a connection back out
    through implicit ORM refreshes while preparing HTTP worker inputs. Feed
    cursor state is committed separately under a final version check.
    """
    expire = db.expire_on_commit
    try:
        db.expire_on_commit = False
        db.commit()
    finally:
        db.expire_on_commit = expire
