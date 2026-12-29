"""Posting today's menu to a shop's Instagram story.

The dashboard draws the story picture (frontend lib/story.js) and sends it
here; Menu Control then publishes it with Instagram's API (the Instagram API with
Instagram Login, for professional accounts: Business or Creator).

  connect   the owner signs in to Instagram (OAuth code flow). The code
            becomes a short-lived token, then a long-lived one (60 days),
            renewed every week while it's connected; stored encrypted
            with INSTAGRAM_TOKEN_KEY.
  post      Instagram fetches the picture from a public address, so the
            JPEG is kept (StoryPost.image) and served at
            /api/instagram/story-image/<key>.jpg until it's done. Then:
            create a STORIES container, wait for it to be FINISHED, and
            publish it.

Permissions asked for: instagram_business_basic (who the account is) and
instagram_business_content_publish (post). Nothing is read from the
account beyond its id and username.

Configured by INSTAGRAM_APP_ID, INSTAGRAM_APP_SECRET and
INSTAGRAM_TOKEN_KEY; INSTAGRAM_API_VERSION picks the Graph API version.
"""
import base64
import hashlib
import hmac
import io
import json
import logging
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from cryptography.fernet import Fernet, InvalidToken
from PIL import Image, ImageOps
from sqlalchemy.orm import Session

from app.models import InstagramConnection, StoryPost

log = logging.getLogger("menucontrol.instagram")

SCOPES = ("instagram_business_basic", "instagram_business_content_publish")
REFRESH_AFTER = timedelta(days=7)      # tokens last 60 days; renew weekly (Instagram allows it after 24 hours)
POLL_SECONDS = 3600
STORY_SIZE = (1080, 1920)
MAX_BYTES = 8 * 1024 * 1024            # Instagram's limit for a story image
DAILY_LIMIT = 25                       # well under Instagram's own (50–100 a day)
KEEP = timedelta(days=1)               # how long a post's record is kept


class InstagramError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


# ── Configuration ────────────────────────────────────────────────────────

def configured() -> bool:
    return all(os.environ.get(k) for k in ("INSTAGRAM_APP_ID", "INSTAGRAM_APP_SECRET", "INSTAGRAM_TOKEN_KEY"))


def api_version() -> str:
    return os.environ.get("INSTAGRAM_API_VERSION", "v27.0")


def _fernet() -> Fernet:
    return Fernet(os.environ["INSTAGRAM_TOKEN_KEY"].encode())


def seal(token: str) -> str:
    return _fernet().encrypt(token.encode()).decode()


def unseal(sealed: str) -> str:
    try:
        return _fernet().decrypt(sealed.encode()).decode()
    except InvalidToken:
        raise InstagramError("The stored Instagram sign-in can't be read. Connect Instagram again.")


# ── HTTP ─────────────────────────────────────────────────────────────────

def _http(method: str, url: str, headers: dict, body: bytes | None) -> tuple[int, bytes]:
    """The one place that talks to Instagram. Tests replace this."""
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            return res.status, res.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def _call(method: str, url: str, params: dict | None = None, form: dict | None = None) -> dict:
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    headers = {"Accept": "application/json", "User-Agent": "menucontrol-instagram"}
    body = None
    if form is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        body = urllib.parse.urlencode(form).encode()
    try:
        status, raw = _http(method, url, headers, body)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise InstagramError(f"Couldn't reach Instagram ({e.__class__.__name__}).")
    try:
        data = json.loads(raw or b"{}")
    except ValueError:
        data = {}
    if status >= 400:
        err = data.get("error") if isinstance(data.get("error"), dict) else {}
        detail = err.get("error_user_msg") or err.get("message") or data.get("error_message") or f"HTTP {status}"
        # 190: the token is no good (expired, or the user took the app away).
        raise InstagramError(f"Instagram said: {detail}", 401 if err.get("code") == 190 else status)
    return data


def _graph(path: str) -> str:
    return f"https://graph.instagram.com/{api_version()}/{path.lstrip('/')}"


# ── Signing in ───────────────────────────────────────────────────────────

def authorize_url(state: str, redirect_uri: str) -> str:
    return "https://www.instagram.com/oauth/authorize?" + urllib.parse.urlencode({
        "client_id": os.environ["INSTAGRAM_APP_ID"], "redirect_uri": redirect_uri, "response_type": "code",
        "scope": ",".join(SCOPES), "state": state, "enable_fb_login": "false"})


def exchange_code(code: str, redirect_uri: str) -> dict:
    """The code from the redirect → a long-lived token, the account's id and
    username, and what it was allowed. Raises if posting wasn't allowed."""
    code = code.removesuffix("#_")
    short = _call("POST", "https://api.instagram.com/oauth/access_token", form={
        "client_id": os.environ["INSTAGRAM_APP_ID"], "client_secret": os.environ["INSTAGRAM_APP_SECRET"],
        "grant_type": "authorization_code", "redirect_uri": redirect_uri, "code": code})
    short = (short.get("data") or [short])[0]          # documented as {"data": [...]}, often sent flat
    allowed = short.get("permissions") or ""
    allowed = set(allowed.split(",") if isinstance(allowed, str) else allowed)
    if allowed and "instagram_business_content_publish" not in allowed:
        raise InstagramError("Posting wasn't allowed. Connect again and leave “publish content” on.", 403)
    long = _call("GET", "https://graph.instagram.com/access_token", params={
        "grant_type": "ig_exchange_token", "client_secret": os.environ["INSTAGRAM_APP_SECRET"],
        "access_token": short["access_token"]})
    me = _call("GET", _graph("me"), params={"fields": "user_id,username", "access_token": long["access_token"]})
    return {"access_token": long["access_token"], "expires_in": long.get("expires_in"),
            "user_id": str(me.get("user_id") or short.get("user_id") or me.get("id")), "username": me.get("username")}


def save_token(conn: InstagramConnection, token: str, expires_in):
    conn.access_token = seal(token)
    now = datetime.utcnow()
    conn.token_refreshed_at = now
    conn.token_expires_at = now + timedelta(seconds=int(expires_in)) if expires_in else now + timedelta(days=60)
    conn.needs_reconnect = False
    conn.last_error = None


def access_token(db: Session, conn: InstagramConnection) -> str:
    """The connection's token, renewed first when it's a week old. A token
    past its date can't be renewed: the owner has to connect again."""
    if conn.needs_reconnect:
        raise InstagramError("Instagram needs connecting again.", 401)
    now = datetime.utcnow()
    if conn.token_expires_at and conn.token_expires_at <= now:
        conn.needs_reconnect = True
        conn.last_error = "The Instagram sign-in ran out. Connect Instagram again."
        db.commit()
        raise InstagramError(conn.last_error, 401)
    token = unseal(conn.access_token)
    if conn.token_refreshed_at is None or now - conn.token_refreshed_at >= REFRESH_AFTER:
        try:
            data = _call("GET", "https://graph.instagram.com/refresh_access_token",
                         params={"grant_type": "ig_refresh_token", "access_token": token})
        except InstagramError as e:
            if e.status in (400, 401):
                conn.needs_reconnect = True
                conn.last_error = "Instagram stopped accepting Menu Control's sign-in. Connect Instagram again."
                db.commit()
            raise
        save_token(conn, data["access_token"], data.get("expires_in"))
        db.commit()
        token = data["access_token"]
    return token


def parse_signed_request(raw: str) -> dict | None:
    """Meta's signed_request (deauthorize and data deletion callbacks):
    base64url(signature).base64url(json), signed with the app secret."""
    try:
        sig, payload = raw.split(".", 1)
        pad = lambda s: s + "=" * (-len(s) % 4)
        expected = hmac.new(os.environ["INSTAGRAM_APP_SECRET"].encode(), payload.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(base64.urlsafe_b64decode(pad(sig)), expected):
            return None
        data = json.loads(base64.urlsafe_b64decode(pad(payload)))
        return data if isinstance(data, dict) else None
    except (ValueError, KeyError, TypeError):
        return None


# ── Posting ──────────────────────────────────────────────────────────────

def clean_story_jpeg(raw: bytes) -> bytes:
    """What the dashboard sent, made safe to hand on: a real picture,
    9:16 at 1080×1920, a plain baseline sRGB JPEG with nothing else in it."""
    if not raw or len(raw) > MAX_BYTES:
        raise InstagramError("The picture is missing or too big.", 400)
    try:
        img = Image.open(io.BytesIO(raw))
        if img.width * img.height > 4096 * 4096:
            raise InstagramError("The picture is too big.", 400)
        img.load()
    except InstagramError:
        raise
    except Exception:
        raise InstagramError("That isn't a picture.", 400)
    img = ImageOps.fit(img.convert("RGB"), STORY_SIZE, method=Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=90, optimize=True)
    return out.getvalue()


def new_image_key() -> str:
    return secrets.token_urlsafe(24)


def publish_story(db: Session, conn: InstagramConnection, post: StoryPost, image_url: str,
                  tries: int = 40, every: float = 3.0):
    """Create the story container, wait for Instagram to finish it, publish
    it. Records the outcome on `post`, and drops its picture either way."""
    try:
        token = access_token(db, conn)
        made = _call("POST", _graph(f"{conn.ig_user_id}/media"),
                     form={"image_url": image_url, "media_type": "STORIES", "access_token": token})
        post.container_id = made["id"]
        db.commit()
        for n in range(tries):
            st = _call("GET", _graph(post.container_id), params={"fields": "status_code", "access_token": token})
            code = st.get("status_code")
            if code == "FINISHED":
                break
            if code in ("ERROR", "EXPIRED"):
                raise InstagramError("Instagram couldn't use the picture.")
            if code == "PUBLISHED":
                break
            time.sleep(every)
        else:
            raise InstagramError("Instagram took too long with the picture. Try again in a few minutes.")
        done = _call("POST", _graph(f"{conn.ig_user_id}/media_publish"),
                     form={"creation_id": post.container_id, "access_token": token})
        post.media_id = done.get("id")
        post.status = "posted"
        post.error = None
    except InstagramError as e:
        post.status = "failed"
        post.error = str(e)
        if e.status == 401:
            conn.needs_reconnect = True
            conn.last_error = str(e)
    except Exception:
        log.exception("Posting story %s failed", post.id)
        post.status = "failed"
        post.error = "Something went wrong posting it. Try again."
    post.image = None
    post.finished_at = datetime.utcnow()
    db.commit()


def posts_today(db: Session, store_id: int) -> int:
    return db.query(StoryPost).filter(StoryPost.store_id == store_id,
                                      StoryPost.created_at >= datetime.utcnow() - timedelta(days=1)).count()


def tidy(db: Session):
    """Old post records and pictures nobody fetched."""
    db.query(StoryPost).filter(StoryPost.created_at < datetime.utcnow() - KEEP).delete()
    db.commit()


def start_refresher(session_factory):
    """Hourly: renew week-old tokens, so a shop that posts rarely doesn't
    find its sign-in ran out, and drop old post records."""
    def loop():
        while True:
            time.sleep(POLL_SECONDS)
            db = session_factory()
            try:
                tidy(db)
                for conn in db.query(InstagramConnection).filter(InstagramConnection.needs_reconnect.is_(False)).all():
                    try:
                        access_token(db, conn)
                    except Exception:
                        db.rollback()
                        log.exception("Instagram token renewal failed for store %s", conn.store_id)
            finally:
                db.close()
    threading.Thread(target=loop, name="instagram-refresher", daemon=True).start()
