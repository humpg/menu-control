"""The TV's side: pairing and the playback feed. No sign-in here — a TV is
identified by the screen token it was given when it was paired.

Pairing, from the TV's end:
  1. POST /api/tv/pair          → {code, secret}; the TV shows the code.
  2. The owner types the code into the dashboard (routers/screens.py).
  3. POST /api/tv/pair/status   {secret} → {token} once claimed.
The code alone is never enough to collect a token: that takes the secret,
which never leaves the TV.
"""
import re
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth import RateLimiter, client_ip, token_hash
from app.db import get_db
from app.models import PairingRequest, Screen
from app import playback

router = APIRouter(prefix="/api/tv", tags=["tv"])

CODE_ALPHABET = "ACDEFGHJKLMNPQRTUVWXY34679"   # nothing that reads as another letter
CODE_LENGTH = 6
PAIRING_MINUTES = 15
SEEN_EVERY = timedelta(seconds=60)

pair_start_limiter = RateLimiter(limit=20, window=60 * 60)
_VIEWPORT = re.compile(r"^(\d{2,5})x(\d{2,5})@(\d(?:\.\d{1,3})?)$")


def read_report(request: Request) -> dict | None:
    """The TV sends `X-Display: <width>x<height>@<pixel ratio>` with each
    poll: the size of the browser window it is actually drawing into."""
    m = _VIEWPORT.match(request.headers.get("x-display", ""))
    if not m:
        return None
    w, h, dpr = int(m[1]), int(m[2]), float(m[3])
    if not (100 <= w <= 20000 and 100 <= h <= 20000 and 0.5 <= dpr <= 6):
        return None
    return {"width": w, "height": h, "dpr": dpr, "browser": request.headers.get("user-agent", "")[:240]}


def new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def normalize_code(code: str) -> str:
    return "".join(ch for ch in (code or "").upper() if ch.isalnum())


class Secret(BaseModel):
    secret: str = Field(min_length=16, max_length=100)


@router.post("/pair")
def start_pairing(request: Request, db: Session = Depends(get_db)):
    if not pair_start_limiter.hit(client_ip(request)):
        raise HTTPException(429, "Too many pairing codes from here. Try again later.")
    now = datetime.utcnow()
    db.query(PairingRequest).filter(PairingRequest.expires_at < now).delete()
    for _ in range(10):
        code = new_code()
        if not db.query(PairingRequest).filter(PairingRequest.code == code).first():
            break
    secret = secrets.token_urlsafe(32)
    db.add(PairingRequest(code=code, secret_hash=token_hash(secret), created_at=now,
                          expires_at=now + timedelta(minutes=PAIRING_MINUTES)))
    db.commit()
    return {"code": code, "secret": secret, "expires_in": PAIRING_MINUTES * 60}


@router.post("/pair/status")
def pairing_status(data: Secret, db: Session = Depends(get_db)):
    req = db.query(PairingRequest).filter(PairingRequest.secret_hash == token_hash(data.secret)).first()
    if req is None or (req.expires_at < datetime.utcnow() and req.screen_id is None):
        return {"status": "expired"}
    if req.screen_id is None:
        return {"status": "waiting"}
    screen = db.get(Screen, req.screen_id)
    # Collected once, then the request is gone.
    db.delete(req)
    db.commit()
    if screen is None:
        return {"status": "expired"}
    return {"status": "paired", "token": screen.token}


@router.get("/screen/{token}")
def play(token: str, request: Request, db: Session = Depends(get_db)):
    screen = db.query(Screen).filter(Screen.token == token).first()
    if screen is None:
        raise HTTPException(404, "This screen isn't paired any more.")
    now = datetime.utcnow()
    # Written at most once a minute, not on every 5-second poll, or
    # straight away when the TV's window changes size.
    report = read_report(request)
    before = screen.reported or {}
    changed = bool(report) and (before.get("width"), before.get("height")) != (report["width"], report["height"])
    if screen.last_seen_at is None or now - screen.last_seen_at > SEEN_EVERY or changed or screen.offline_since:
        screen.last_seen_at = now
        screen.offline_since = None          # back on: the outage is over
        if report:
            screen.reported = {**report, "at": now.isoformat() + "Z"}
        db.commit()
    payload = playback.build(db, screen)
    tag = playback.etag(payload)
    headers = {"ETag": tag, "Cache-Control": "no-cache"}
    if request.headers.get("if-none-match") == tag:
        return Response(status_code=304, headers=headers)
    return JSONResponse(payload, headers=headers)
