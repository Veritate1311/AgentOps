"""Run periodically: python -m agentops.cleanup. Never deletes audit records."""

from datetime import timedelta

from sqlalchemy import delete, or_, select

from .database import factory
from .models import AuditEvent, AuthTransaction, Session, now


def cleanup(db):
    point = now()
    expired = list(
        db.scalars(
            select(Session)
            .where(or_(Session.expires_at <= point, Session.last_seen_at <= point - timedelta(minutes=30)))
            .with_for_update(skip_locked=True)
        )
    )
    for session in expired:
        db.add(AuditEvent(actor_id=session.user_id, action="auth.session_expired", result="cleanup"))
        db.delete(session)
    sessions = len(expired)
    transactions = db.execute(delete(AuthTransaction).where(AuthTransaction.expires_at <= point)).rowcount
    db.commit()
    return {"sessions": sessions, "transactions": transactions}


if __name__ == "__main__":
    with factory() as db:
        print(cleanup(db))
