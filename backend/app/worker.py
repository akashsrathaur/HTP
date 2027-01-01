"""Bounded local outbox drain. No external side effects."""

from backend.app.database import engine, sessions
from backend.app.operations import work_once


def drain() -> int:
    db = engine()
    pool = sessions(db)
    processed = 0
    try:
        while processed < 100:
            with pool.begin() as session:
                if not work_once(session):
                    break
            processed += 1
        return processed
    finally:
        db.dispose()


if __name__ == "__main__":
    print("Local jobs processed", drain())
