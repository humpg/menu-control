"""Instagram: connect a shop's account, and post today's menu to its story.

  GET    /api/instagram                    connected? as whom?
  POST   /api/instagram/connect            the Instagram sign-in address (owner only)
  GET    /api/instagram/callback           Instagram sends the owner back here
  DELETE /api/instagram                    disconnect (owner only)
  POST   /api/instagram/stories            the story picture (a JPEG); posts it
  GET    /api/instagram/stories/{id}       how that's going
  GET    /api/instagram/story-image/{key}.jpg   the picture, for Instagram to fetch
  POST   /api/instagram/deauthorize        Meta: someone removed the app
  POST   /api/instagram/data-deletion      Meta: someone asked for their data to go

Owners and managers can post; only the owner connects or disconnects, as
with Square.
"""
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app import billing, instagram
from app.auth import current_store, owner_store, token_hash
from app.db import SessionLocal, get_db
from app.models import InstagramConnection, InstagramOAuthState, Store, StoryPost
from app.routers.account import public_url

router = APIRouter(prefix="/api/instagram", tags=["instagram"])
STATE_MINUTES = 10
STUCK = timedelta(minutes=5)       # a post still "posting" after this is taken as failed


def _conn(db: Session, store: Store) -> InstagramConnection | None:
    return db.query(InstagramConnection).filter(InstagramConnection.store_id == store.id).first()


def _redirect_uri(request: Request) -> str:
    return f"{public_url(request)}/api/instagram/callback"


@router.get("")
def status(request: Request, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    conn = _conn(db, store)
    base = {"available": instagram.configured(), "redirect_url": _redirect_uri(request)}
    if conn is None:
        return {**base, "connected": False}
    return {**base, "connected": True, "username": conn.username, "needs_reconnect": conn.needs_reconnect,
            "last_error": conn.last_error, "posts_today": instagram.posts_today(db, store.id),
            "daily_limit": instagram.DAILY_LIMIT}


@router.post("/connect")
def connect(request: Request, store: Store = Depends(owner_store), db: Session = Depends(get_db)):
    if not instagram.configured():
        raise HTTPException(503, "Posting to Instagram isn't switched on yet.")
    billing.require_pro(db, store, "Posting straight to Instagram")
    raw = secrets.token_urlsafe(24)
    db.query(InstagramOAuthState).filter(InstagramOAuthState.expires_at < datetime.utcnow()).delete()
    db.add(InstagramOAuthState(store_id=store.id, state_hash=token_hash(raw),
                               expires_at=datetime.utcnow() + timedelta(minutes=STATE_MINUTES)))
    db.commit()
    return {"url": instagram.authorize_url(raw, _redirect_uri(request))}


@router.get("/callback")
def callback(request: Request, state: str = "", code: str = "", error: str = "", db: Session = Depends(get_db)):
    back = public_url(request) + "/app/instagram"
    req = db.query(InstagramOAuthState).filter(InstagramOAuthState.state_hash == token_hash(state)).first() if state else None
    if req is None or req.expires_at < datetime.utcnow():
        return RedirectResponse(back + "?error=expired", status_code=303)
    store_id = req.store_id
    db.delete(req)
    db.commit()
    if error or not code:
        return RedirectResponse(back + "?error=declined", status_code=303)
    try:
        data = instagram.exchange_code(code, _redirect_uri(request))
    except instagram.InstagramError as e:
        return RedirectResponse(back + ("?error=publish" if e.status == 403 else "?error=instagram"), status_code=303)
    conn = db.query(InstagramConnection).filter(InstagramConnection.store_id == store_id).first()
    if conn is None:
        conn = InstagramConnection(store_id=store_id, ig_user_id=data["user_id"], access_token="")
        db.add(conn)
    conn.ig_user_id = data["user_id"]
    conn.username = data.get("username")
    instagram.save_token(conn, data["access_token"], data.get("expires_in"))
    db.commit()
    return RedirectResponse(back + "?connected=1", status_code=303)


@router.delete("")
def disconnect(store: Store = Depends(owner_store), db: Session = Depends(get_db)):
    conn = _conn(db, store)
    if conn is None:
        raise HTTPException(404, "Instagram isn't connected.")
    db.delete(conn)
    db.commit()
    return {"connected": False}


def _post_out(p: StoryPost) -> dict:
    status = p.status
    if status == "posting" and datetime.utcnow() - p.created_at > STUCK:
        status = "failed"
    return {"id": p.id, "status": status, "error": p.error if status == "failed" else None,
            "created_at": p.created_at.isoformat() + "Z"}


def _publish(post_id: int, image_url: str):
    db = SessionLocal()
    try:
        post = db.get(StoryPost, post_id)
        conn = db.query(InstagramConnection).filter(InstagramConnection.store_id == post.store_id).first() if post else None
        if post is None:
            return
        if conn is None:
            post.status, post.error, post.image = "failed", "Instagram was disconnected.", None
            db.commit()
            return
        instagram.publish_story(db, conn, post, image_url)
    finally:
        db.close()


@router.post("/stories")
async def post_story(request: Request, background: BackgroundTasks, file: UploadFile = File(...),
                     store: Store = Depends(current_store), db: Session = Depends(get_db)):
    conn = _conn(db, store)
    if conn is None or not instagram.configured():
        raise HTTPException(409, "Connect Instagram first.")
    if conn.needs_reconnect:
        raise HTTPException(409, "Instagram needs connecting again.")
    billing.require_pro(db, store, "Posting straight to Instagram")
    busy = db.query(StoryPost).filter(StoryPost.store_id == store.id, StoryPost.status == "posting",
                                      StoryPost.created_at > datetime.utcnow() - STUCK).first()
    if busy:
        raise HTTPException(409, "A story is already on its way. Wait for it to finish.")
    if instagram.posts_today(db, store.id) >= instagram.DAILY_LIMIT:
        raise HTTPException(429, f"That's {instagram.DAILY_LIMIT} stories in a day. Try again tomorrow.")
    raw = await file.read(instagram.MAX_BYTES + 1)
    try:
        jpeg = instagram.clean_story_jpeg(raw)
    except instagram.InstagramError as e:
        raise HTTPException(e.status or 400, str(e))
    post = StoryPost(store_id=store.id, image_key=instagram.new_image_key(), image=jpeg, status="posting")
    db.add(post)
    db.commit()
    background.add_task(_publish, post.id, f"{public_url(request)}/api/instagram/story-image/{post.image_key}.jpg")
    return _post_out(post)


@router.get("/stories/{post_id}")
def story_status(post_id: int, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    post = db.get(StoryPost, post_id)
    if post is None or post.store_id != store.id:
        raise HTTPException(404, "Not found.")
    return _post_out(post)


@router.get("/story-image/{key}.jpg")
def story_image(key: str, db: Session = Depends(get_db)):
    """Public on purpose (Instagram has to fetch it), but only by its
    unguessable key, and only until the post is done."""
    post = db.query(StoryPost).filter(StoryPost.image_key == key).first()
    if post is None or post.image is None:
        raise HTTPException(404, "Not found.")
    return Response(post.image, media_type="image/jpeg", headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"})


def _forget(user_id: str, db: Session) -> int:
    rows = db.query(InstagramConnection).filter(InstagramConnection.ig_user_id == str(user_id)).all()
    for conn in rows:
        db.query(StoryPost).filter(StoryPost.store_id == conn.store_id).delete()
        db.delete(conn)
    db.commit()
    return len(rows)


@router.post("/deauthorize")
def deauthorize(signed_request: str = Form(""), db: Session = Depends(get_db)):
    """Meta calls this when someone removes Menu Control from their Instagram
    account: forget that connection."""
    data = instagram.parse_signed_request(signed_request) if instagram.configured() else None
    if not data or not data.get("user_id"):
        raise HTTPException(400, "Bad signed request.")
    _forget(data["user_id"], db)
    return {"ok": True}


@router.post("/data-deletion")
def data_deletion(request: Request, signed_request: str = Form(""), db: Session = Depends(get_db)):
    """Meta's data deletion callback. Menu Control keeps only the connection (the
    account id, username and token) and pictures waiting to be posted; all
    of it goes at once, so the answer is that it's done."""
    data = instagram.parse_signed_request(signed_request) if instagram.configured() else None
    if not data or not data.get("user_id"):
        raise HTTPException(400, "Bad signed request.")
    _forget(data["user_id"], db)
    code = secrets.token_hex(8)
    return {"url": f"{public_url(request)}/privacy#instagram", "confirmation_code": code}
