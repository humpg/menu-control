"""Sign up, sign in, sign out, and who am I."""
import hmac
import os
import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.auth import (_DUMMY_HASH, _bearer, client_ip, current_user, hash_password,
                      login_limiter, signup_limiter, start_session, token_hash, verify_password)
from app import access, billing, demo, oneshop
from app.db import get_db
from app.menu import TEMPLATE_ORDER, fill_from_template, store_out, template_list
from app.models import AuthSession, Store, User

router = APIRouter(prefix="/api", tags=["accounts"])

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _email(v: str) -> str:
    v = (v or "").strip().lower()
    if len(v) > 254 or not _EMAIL.match(v):
        raise ValueError("Enter a valid email address.")
    return v


class SignUp(BaseModel):
    email: str
    signup_code: str = Field("", max_length=100)
    password: str = Field(min_length=10, max_length=200)
    store_name: str = Field(min_length=1, max_length=80)
    template: str = "blank"

    @field_validator("email")
    @classmethod
    def _e(cls, v):
        return _email(v)

    @field_validator("store_name")
    @classmethod
    def _name(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("Give your shop a name.")
        return v

    @field_validator("template")
    @classmethod
    def _tpl(cls, v):
        if v not in TEMPLATE_ORDER:
            raise ValueError("Pick one of the templates.")
        return v


class SignIn(BaseModel):
    email: str
    password: str = Field(max_length=200)


def _me(user: User) -> dict:
    return {"user": {"email": user.email, "role": user.role}, "store": store_out(user.store)}


def signup_code() -> str:
    """While SIGNUP_CODE is set, only people given the code can sign up.
    For before there are terms, a privacy policy and password reset; unset
    it to open sign-up to everyone."""
    return (os.environ.get("SIGNUP_CODE") or "").strip()


@router.get("/site-info")
def site_info(request: Request, db: Session = Depends(get_db)):
    from app import square
    from app.sample import sample_list, sample_menu_id
    # square_available: whether a shop can connect Square here yet. The
    # front page names Square only once it is, so it can't promise the
    # connection before it's switched on.
    # private / locked: app/access.py. A locked browser isn't told where the
    # sample shops are, since the pages that show them are shut to it.
    # one_shop / needs_setup: app/oneshop.py. A shop's own copy has no
    # sign-up code, and its first visitor sets it up.
    # demo: app/demo.py. A demo site shows the software and where to get
    # it, and offers no sign-up.
    shut = access.locked(request)
    return {"signup_code_required": bool(signup_code()) and not oneshop.on(),
            "one_shop": oneshop.on(), "needs_setup": oneshop.needs_setup(db), "demo": demo.on(),
            "sample_menu_id": None if shut else (sample_menu_id() or None),
            "samples": [] if shut else sample_list(), "square_available": square.configured(),
            "private": access.private(), "locked": shut}


class SiteAccess(BaseModel):
    code: str = Field("", max_length=200)


@router.post("/site-access")
def site_access(data: SiteAccess, request: Request, response: Response, db: Session = Depends(get_db)):
    """Open the private pages for this browser: with the access code, or
    for a shop that is signed in (it already knows what the product is)."""
    if not access.private():
        return {"ok": True}
    try:
        current_user(request, db)
        signed_in = True
    except HTTPException:
        signed_in = False
    if not signed_in:
        if not access.access_limiter.hit(client_ip(request)):
            raise HTTPException(429, "Too many tries. Wait a few minutes.")
        if not access.right(data.code):
            raise HTTPException(403, "That code isn't right. Check it and try again.")
    access.unlock(request, response)
    return {"ok": True}


@router.get("/templates")
def templates():
    return template_list()


@router.post("/signup")
def signup(data: SignUp, request: Request, db: Session = Depends(get_db)):
    if not signup_limiter.hit(client_ip(request)):
        raise HTTPException(429, "Too many sign-ups from here. Try again later.")
    if demo.on():
        # A demo site takes on no new shops, with or without a sign-up code.
        raise HTTPException(403, "This site is a demo, so it isn't taking new shops.")
    if oneshop.on():
        # A shop's own copy: the first sign-up is its setup, and the only one.
        if not oneshop.needs_setup(db):
            raise HTTPException(403, "This shop is already set up. Sign in, or ask the owner to invite you.")
    else:
        code = signup_code()
        if code and not hmac.compare_digest(data.signup_code.strip().encode(), code.encode()):
            raise HTTPException(403, "Sign-up is by invitation for now. Check the sign-up code.")
    if db.query(User).filter(User.email == data.email).first():
        raise HTTPException(409, "There's already an account with that email. Sign in instead.")
    store = Store(name=data.store_name)
    billing.start_trial(store)
    db.add(store)
    db.flush()
    fill_from_template(db, store, data.template)
    user = User(store_id=store.id, email=data.email, password_hash=hash_password(data.password))
    db.add(user)
    db.flush()
    token = start_session(db, user)
    return {"token": token, **_me(user)}


@router.post("/login")
def login(data: SignIn, request: Request, db: Session = Depends(get_db)):
    email = (data.email or "").strip().lower()
    # Limit per address and per account, so neither one machine nor a
    # spread of machines can grind on one password.
    if not (login_limiter.hit(f"ip:{client_ip(request)}") and login_limiter.hit(f"email:{email}")):
        raise HTTPException(429, "Too many tries. Wait a few minutes and try again.")
    user = db.query(User).filter(User.email == email).first()
    ok = verify_password(data.password, user.password_hash if user else _DUMMY_HASH)
    if not (user and ok):
        raise HTTPException(401, "That email and password don't match.")
    token = start_session(db, user)
    return {"token": token, **_me(user)}


@router.post("/logout")
def logout(request: Request, db: Session = Depends(get_db)):
    token = _bearer(request)
    if token:
        db.query(AuthSession).filter(AuthSession.token_hash == token_hash(token)).delete()
        db.commit()
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return _me(user)
