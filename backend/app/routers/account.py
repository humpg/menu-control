"""The owner's account: forgot password, reset it, download everything,
and delete the shop.

Forgot password answers the same whatever the email, so it can't be used
to find out who has an account. A reset signs the owner out everywhere.
Deleting the shop needs the password again and removes every row and
uploaded picture; there is no undo, so the dashboard offers the download
first.
"""
import os
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import billing, mailer
from app.auth import RateLimiter, client_ip, current_user, hash_password, require_owner, token_hash, verify_password
from app.db import get_db
from app.media import remove_file
from app.menu import editor_menu, store_out
from app.models import AuthSession, PasswordReset, Screen, Slide, Upload, User

router = APIRouter(prefix="/api", tags=["account"])

RESET_MINUTES = 30
forgot_limiter = RateLimiter(limit=5, window=60 * 60)       # per address and per email
reset_limiter = RateLimiter(limit=20, window=15 * 60)


def public_url(request: Request) -> str:
    """Where links in emails point. PUBLIC_URL in production; otherwise the
    address this request came in on."""
    base = (os.environ.get("PUBLIC_URL") or "").rstrip("/")
    if base:
        return base
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    return f"{proto}://{request.headers.get('host', request.url.netloc)}"


class Forgot(BaseModel):
    email: str = Field(max_length=254)


class Reset(BaseModel):
    token: str = Field(min_length=20, max_length=100)
    password: str = Field(min_length=10, max_length=200)


class Confirm(BaseModel):
    password: str = Field(max_length=200)
    store_name: str = Field(max_length=80)


@router.get("/password/email-available")
def email_available():
    """Whether 'Forgot password' can send email here, so the sign-in page
    says the right thing."""
    return {"available": mailer.configured()}


@router.post("/password/forgot")
def forgot(data: Forgot, request: Request, db: Session = Depends(get_db)):
    email = (data.email or "").strip().lower()
    if not (forgot_limiter.hit(f"ip:{client_ip(request)}") and forgot_limiter.hit(f"email:{email}")):
        raise HTTPException(429, "Too many requests. Try again in an hour.")
    if not mailer.configured():
        raise HTTPException(503, "Password reset by email isn't set up yet. Contact support to reset it.")
    user = db.query(User).filter(User.email == email).first()
    if user:
        raw = secrets.token_urlsafe(32)
        now = datetime.utcnow()
        db.add(PasswordReset(user_id=user.id, token_hash=token_hash(raw), created_at=now,
                             expires_at=now + timedelta(minutes=RESET_MINUTES)))
        db.commit()
        link = f"{public_url(request)}/reset-password?token={raw}"
        mailer.send(user.email, "Reset your Menu Control password",
                    f"Someone asked to reset the password for {user.email}.\n\n"
                    f"To choose a new one, open this link within {RESET_MINUTES} minutes:\n{link}\n\n"
                    "If it wasn't you, ignore this email; your password stays the same.")
    # The same answer whether or not there is an account.
    return {"ok": True}


@router.post("/password/reset")
def reset(data: Reset, request: Request, db: Session = Depends(get_db)):
    if not reset_limiter.hit(client_ip(request)):
        raise HTTPException(429, "Too many tries. Wait a few minutes.")
    req = db.query(PasswordReset).filter(PasswordReset.token_hash == token_hash(data.token)).first()
    if req is None or req.used_at is not None or req.expires_at < datetime.utcnow():
        raise HTTPException(400, "That reset link has expired or was already used. Ask for a new one.")
    user = db.get(User, req.user_id)
    user.password_hash = hash_password(data.password)
    req.used_at = datetime.utcnow()
    # Every other reset link for this account stops working, and every
    # session is signed out: whoever had the old password is out.
    db.query(PasswordReset).filter(PasswordReset.user_id == user.id, PasswordReset.id != req.id).delete()
    db.query(AuthSession).filter(AuthSession.user_id == user.id).delete()
    db.commit()
    return {"ok": True}


@router.get("/account/export")
def export(user: User = Depends(require_owner), db: Session = Depends(get_db)):
    """Everything the shop has entered, as JSON. Pictures are listed by
    address; links and tokens are left out."""
    store = user.store
    screens = db.query(Screen).filter(Screen.store_id == store.id).all()
    slides = db.query(Slide).filter(Slide.store_id == store.id).all()
    uploads = db.query(Upload).filter(Upload.store_id == store.id).all()
    return {
        "exported_at": datetime.utcnow().isoformat() + "Z",
        "account": {"email": user.email, "created_at": user.created_at.isoformat() + "Z"},
        "store": {k: v for k, v in store_out(store).items() if k not in ("public_id", "version")},
        "menu": editor_menu(db, store)["sections"],
        "screens": [{"name": s.name, "orientation": s.orientation, "layout": s.layout, "display": s.display,
                     "slides": [{"kind": sl.kind, "title": sl.title, "body": sl.body, "seconds": sl.seconds,
                                 "days": sl.days, "start_time": sl.start_time, "end_time": sl.end_time,
                                 "start_date": sl.start_date, "end_date": sl.end_date}
                                for sl in slides if sl.screen_id == s.id]} for s in screens],
        "pictures": [f"/media/{u.filename}" for u in uploads],
    }


@router.delete("/account")
def delete_account(data: Confirm, user: User = Depends(require_owner), db: Session = Depends(get_db)):
    store = user.store
    if not verify_password(data.password, user.password_hash):
        raise HTTPException(403, "That password isn't right.")
    if data.store_name.strip() != store.name:
        raise HTTPException(400, "Type the shop's name exactly as it appears, to confirm.")
    try:
        billing.cancel_now(db, store)
    except billing.BillingError as e:
        raise HTTPException(502, f"The Pro subscription couldn't be cancelled, so nothing was deleted. Try again. ({e})")
    files = [u.filename for u in db.query(Upload).filter(Upload.store_id == store.id)]
    # Rows that point at the store are removed by the database's own
    # ON DELETE CASCADE (foreign keys are on; see db.py).
    db.delete(store)
    db.commit()
    for f in files:
        remove_file(f)
    return {"ok": True}
