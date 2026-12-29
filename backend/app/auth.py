"""Passwords, sessions, rate limits and the signed-in-store dependency.

Every owner-side route gets the store through `current_store`, and every
lookup of a row by id goes through `owned()`, which answers 404 for a row
that belongs to any other store. A route that skips `owned()` is the one
way one shop could reach another's menu, so the isolation tests try every
route with the wrong store's ids.
"""
import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import AuthSession, Store, User

SESSION_DAYS = 30
# scrypt at n=2**14, r=8: about 16 MB and a few tens of ms per check.
_SCRYPT = dict(n=2 ** 14, r=8, p=1, dklen=32)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), **_SCRYPT)
    return hmac.compare_digest(digest.hex(), digest_hex)


# Checked against when the email is unknown, so a wrong email takes as long
# as a wrong password and the timing doesn't say which accounts exist.
_DUMMY_HASH = hash_password(secrets.token_hex(8))


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.utcnow()
    db.add(AuthSession(user_id=user.id, token_hash=token_hash(token), created_at=now,
                       last_used_at=now, expires_at=now + timedelta(days=SESSION_DAYS)))
    user.last_login_at = now
    db.commit()
    return token


class RateLimiter:
    """At most `limit` hits per key in a sliding `window` seconds.

    In memory: the app runs one worker on one machine, so this sees every
    request. A restart forgets it, which only ever loosens the limit."""

    def __init__(self, limit: int, window: float):
        self.limit, self.window = limit, window
        self._hits = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True

    def reset(self):
        with self._lock:
            self._hits.clear()


login_limiter = RateLimiter(limit=10, window=15 * 60)
signup_limiter = RateLimiter(limit=5, window=60 * 60)


def client_ip(request: Request) -> str:
    # Fly puts the real client address here; locally there is none.
    return request.headers.get("fly-client-ip") or (request.client.host if request.client else "?")


def _bearer(request: Request) -> str | None:
    h = request.headers.get("authorization", "")
    return h[7:].strip() if h.lower().startswith("bearer ") else None


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = _bearer(request)
    if not token:
        raise HTTPException(401, "Sign in to continue.")
    sess = db.query(AuthSession).filter(AuthSession.token_hash == token_hash(token)).first()
    now = datetime.utcnow()
    if sess is None or sess.expires_at < now:
        raise HTTPException(401, "Your session has ended. Sign in again.")
    # Sliding expiry, written at most once an hour.
    if now - sess.last_used_at > timedelta(hours=1):
        sess.last_used_at = now
        sess.expires_at = now + timedelta(days=SESSION_DAYS)
        db.commit()
    return sess.user


def require_owner(user: User = Depends(current_user)) -> User:
    """For what only the shop's owner may do: the team, Square's sign-in,
    exporting and deleting the shop. Managers can do everything else."""
    if user.role != "owner":
        raise HTTPException(403, "Only the shop's owner can do that.")
    return user


def owner_store(user: User = Depends(require_owner)) -> Store:
    return user.store


def current_store(user: User = Depends(current_user)) -> Store:
    return user.store


def owned(db: Session, model, row_id: int, store: Store):
    """The row with this id if it belongs to `store`, otherwise 404 —
    the same answer as for an id that doesn't exist at all."""
    row = db.get(model, row_id)
    if row is None or row.store_id != store.id:
        raise HTTPException(404, "Not found.")
    return row
