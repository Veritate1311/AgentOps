"""Owner-operated platform-administrator assignment; no public API or automatic bootstrap."""

import argparse
from uuid import UUID

from sqlalchemy import select

from .database import factory
from .models import AuditEvent, PlatformAdmin, User


def appoint(db, user_id):
    # Lock the chosen account. Only a database-authorized operator can invoke this command.
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if not user or not user.active or not user.onboarded:
        raise ValueError("Choose an active existing account with a completed profile")
    if db.get(PlatformAdmin, user_id):
        return False
    db.add(PlatformAdmin(user_id=user_id))
    db.add(
        AuditEvent(
            action="platform_admin.bootstrap",
            result="granted",
            resource=user_id,
            details={"user_id": user_id, "source": "owner_cli"},
        )
    )
    db.commit()
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user-id", type=UUID, required=True, help="Internal account UUID, not an email")
    parser.add_argument("--confirm", action="store_true", help="Explicitly authorize platform administration")
    args = parser.parse_args(argv)
    if not args.confirm:
        parser.error("Review the account UUID and supply --confirm to grant platform administration")
    with factory() as db:
        try:
            changed = appoint(db, str(args.user_id))
        except ValueError as error:
            parser.exit(1, str(error) + "\n")
    print(
        "Platform administrator assigned; audit event recorded."
        if changed
        else "Account already has this assignment; no changes made."
    )


if __name__ == "__main__":
    main()
