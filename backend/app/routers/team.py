"""A shop's team: the owner, and managers the owner invites.

The owner makes a one-time invite link (valid 7 days) and sends it however
they like. Whoever opens it sets an email and password and joins as a
manager: they can do everything except manage the team, connect or
disconnect Square, and export or delete the shop (auth.require_owner).
No email service and no sign-up code are needed.
"""
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app import billing
from app.auth import (RateLimiter, client_ip, current_user, hash_password, require_owner, start_session,
                      token_hash)
from app.db import get_db
from app.menu import store_out
from app.models import AuthSession, Invite, Store, User
from app.routers.accounts import _email

router = APIRouter(prefix="/api", tags=["team"])

INVITE_DAYS = 7
MAX_TEAM = 20
join_limiter = RateLimiter(limit=10, window=15 * 60)


def _member(u: User, me: User) -> dict:
    return {"id": u.id, "email": u.email, "role": u.role, "you": u.id == me.id,
            "created_at": u.created_at.isoformat() + "Z",
            "last_login_at": u.last_login_at.isoformat() + "Z" if u.last_login_at else None}


@router.get("/team")
def team(user: User = Depends(current_user), db: Session = Depends(get_db)):
    members = db.query(User).filter(User.store_id == user.store_id).order_by(User.id).all()
    out = {"members": [_member(u, user) for u in members]}
    if user.role == "owner":
        now = datetime.utcnow()
        out["invites"] = [{"id": i.id, "role": i.role, "expires_at": i.expires_at.isoformat() + "Z"}
                          for i in db.query(Invite).filter(Invite.store_id == user.store_id, Invite.used_at.is_(None),
                                                           Invite.expires_at > now).order_by(Invite.id)]
    return out


@router.post("/team/invites")
def invite(user: User = Depends(require_owner), db: Session = Depends(get_db)):
    if db.query(User).filter(User.store_id == user.store_id).count() >= MAX_TEAM:
        raise HTTPException(400, f"A team can have up to {MAX_TEAM} people.")
    billing.require_pro(db, user.store, "Inviting a manager")
    raw = secrets.token_urlsafe(24)
    inv = Invite(store_id=user.store_id, token_hash=token_hash(raw), role="manager", created_by=user.id,
                 expires_at=datetime.utcnow() + timedelta(days=INVITE_DAYS))
    db.add(inv)
    db.commit()
    # The token is shown once, in the link; only its hash is kept.
    return {"id": inv.id, "token": raw, "expires_at": inv.expires_at.isoformat() + "Z"}


@router.delete("/team/invites/{invite_id}")
def cancel_invite(invite_id: int, user: User = Depends(require_owner), db: Session = Depends(get_db)):
    inv = db.get(Invite, invite_id)
    if inv is None or inv.store_id != user.store_id:
        raise HTTPException(404, "Not found.")
    db.delete(inv)
    db.commit()
    return {"ok": True}


@router.delete("/team/members/{user_id}")
def remove_member(user_id: int, user: User = Depends(require_owner), db: Session = Depends(get_db)):
    """Take a manager off the team. Their sign-ins end at once."""
    member = db.get(User, user_id)
    if member is None or member.store_id != user.store_id:
        raise HTTPException(404, "Not found.")
    if member.role == "owner":
        raise HTTPException(400, "The owner can't be removed. To close the shop, delete it from Account.")
    db.query(AuthSession).filter(AuthSession.user_id == member.id).delete()
    db.delete(member)
    db.commit()
    return {"ok": True}


# ── Joining ──────────────────────────────────────────────────────────────

def _open_invite(db, raw: str) -> Invite:
    inv = db.query(Invite).filter(Invite.token_hash == token_hash(raw)).first()
    if inv is None or inv.used_at is not None or inv.expires_at < datetime.utcnow():
        raise HTTPException(404, "This invite has been used, has run out, or was cancelled. Ask for a new one.")
    return inv


@router.get("/join/{token}")
def join_info(token: str, db: Session = Depends(get_db)):
    inv = _open_invite(db, token)
    return {"store_name": db.get(Store, inv.store_id).name, "role": inv.role}


class JoinIn(BaseModel):
    email: str
    password: str = Field(min_length=10, max_length=200)

    @field_validator("email")
    @classmethod
    def _e(cls, v):
        return _email(v)


@router.post("/join/{token}")
def join(token: str, data: JoinIn, request: Request, db: Session = Depends(get_db)):
    if not join_limiter.hit(client_ip(request)):
        raise HTTPException(429, "Too many tries. Wait a few minutes.")
    inv = _open_invite(db, token)
    if db.query(User).filter(User.email == data.email).first():
        raise HTTPException(409, "That email already has a Menu Control sign-in. Use another, or sign in with it.")
    user = User(store_id=inv.store_id, email=data.email, password_hash=hash_password(data.password), role=inv.role)
    db.add(user)
    inv.used_at = datetime.utcnow()
    db.flush()
    tok = start_session(db, user)
    return {"token": tok, "user": {"email": user.email, "role": user.role}, "store": store_out(user.store)}
