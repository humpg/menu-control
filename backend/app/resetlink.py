"""A password reset link, made on the device itself.

For a shop running its own copy (ONE_SHOP=1, app/oneshop.py), where there
is no email to send a link through and nobody to call. Run on the device:

    python -m app.resetlink owner@example.com

It prints a link that works once, for 30 minutes, exactly like the emailed
one, and signs that account out everywhere when it is used. Whoever can run
commands on the device can already read its database, so this gives them
nothing they didn't have.
"""
import os
import secrets
import sys
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.auth import token_hash
from app.models import PasswordReset, User

RESET_MINUTES = 30          # the same as routers/account.py


def make(db: Session, email: str, base: str) -> str | None:
    """A fresh reset link for that account, or None if there isn't one."""
    user = db.query(User).filter(User.email == (email or "").strip().lower()).first()
    if user is None:
        return None
    raw = secrets.token_urlsafe(32)
    now = datetime.utcnow()
    db.add(PasswordReset(user_id=user.id, token_hash=token_hash(raw), created_at=now,
                         expires_at=now + timedelta(minutes=RESET_MINUTES)))
    db.commit()
    return f"{base.rstrip('/')}/reset-password?token={raw}"


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Usage: python -m app.resetlink <the account's email>")
        return 2
    from app.db import SessionLocal
    # PUBLIC_URL is the address people type to reach this device. Without
    # it the link is written for the device itself.
    base = os.environ.get("PUBLIC_URL") or "http://localhost:8000"
    db = SessionLocal()
    try:
        link = make(db, argv[1], base)
        if link is None:
            emails = sorted(u.email for u in db.query(User).all())
            print("No account here uses that email.")
            print("Accounts on this device: " + (", ".join(emails) if emails else "none yet"))
            return 1
    finally:
        db.close()
    print(f"Open this within {RESET_MINUTES} minutes to choose a new password:")
    print(link)
    if not os.environ.get("PUBLIC_URL"):
        print("From another phone or computer, replace 'localhost:8000' with this device's address.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
