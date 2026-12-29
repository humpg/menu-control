"""The owner's Square connection, and Square's notifications.

  GET    /api/square              status for the dashboard
  POST   /api/square/connect      → Square's sign-in page address
  GET    /api/square/callback     Square sends the owner back here
  GET    /api/square/locations    the account's locations
  POST   /api/square/location     pick one and import its items
  POST   /api/square/sync         update now
  DELETE /api/square              disconnect
  POST   /api/square/webhook      Square's catalog.version.updated

The callback is reached by a browser redirect, so it carries no session
header; it finds its store through the one-time `state` instead.
"""
import json
import os
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import square
from app.auth import current_store, owner_store, token_hash
from app.db import SessionLocal, get_db
from app.menu import customer_allergens
from app.models import Item, Section, SquareConnection, SquareOAuthState, Store
from app.routers.account import public_url

router = APIRouter(prefix="/api/square", tags=["square"])
STATE_MINUTES = 10


def _conn(db: Session, store: Store) -> SquareConnection | None:
    return db.query(SquareConnection).filter(SquareConnection.store_id == store.id).first()


def _need(db, store) -> SquareConnection:
    conn = _conn(db, store)
    if conn is None:
        raise HTTPException(404, "Square isn't connected.")
    return conn


def _fail(e: square.SquareError):
    raise HTTPException(502, str(e))


class PickLocation(BaseModel):
    location_id: str = Field(min_length=1, max_length=64)
    mode: str = "add"          # add: keep the current menu; replace: start from Square's


@router.get("")
def status(store: Store = Depends(current_store), db: Session = Depends(get_db)):
    conn = _conn(db, store)
    base = {"available": square.configured(), "environment": square.env(),
            "redirect_url": f"{public_url_for_docs()}/api/square/callback"}
    if conn is None:
        return {**base, "connected": False}
    linked = db.query(Item).filter(Item.store_id == store.id, Item.square_item_id.isnot(None)).count()
    return {**base, "connected": True, "merchant_name": conn.merchant_name, "location_id": conn.location_id,
            "location_name": conn.location_name, "linked_items": linked, "needs_reconnect": conn.needs_reconnect,
            "last_synced_at": conn.last_synced_at.isoformat() + "Z" if conn.last_synced_at else None,
            "last_error": conn.last_error}


def public_url_for_docs() -> str:
    return (os.environ.get("PUBLIC_URL") or "").rstrip("/") or "https://YOUR-MENU-CONTROL-ADDRESS"


@router.post("/connect")
def connect(store: Store = Depends(owner_store), db: Session = Depends(get_db)):
    if not square.configured():
        raise HTTPException(503, "The Square connection isn't switched on yet.")
    raw = secrets.token_urlsafe(24)
    db.query(SquareOAuthState).filter(SquareOAuthState.expires_at < datetime.utcnow()).delete()
    db.add(SquareOAuthState(store_id=store.id, state_hash=token_hash(raw),
                            expires_at=datetime.utcnow() + timedelta(minutes=STATE_MINUTES)))
    db.commit()
    return {"url": square.authorize_url(raw)}


@router.get("/callback")
def callback(request: Request, state: str = "", code: str = "", error: str = "", db: Session = Depends(get_db)):
    back = public_url(request) + "/app/square"
    req = db.query(SquareOAuthState).filter(SquareOAuthState.state_hash == token_hash(state)).first() if state else None
    if req is None or req.expires_at < datetime.utcnow():
        return RedirectResponse(back + "?error=expired", status_code=303)
    store_id = req.store_id
    db.delete(req)
    db.commit()
    if error or not code:
        return RedirectResponse(back + "?error=declined", status_code=303)
    try:
        data = square.exchange_code(code)
    except square.SquareError:
        return RedirectResponse(back + "?error=square", status_code=303)
    conn = db.query(SquareConnection).filter(SquareConnection.store_id == store_id).first()
    if conn and conn.merchant_id != data.get("merchant_id"):
        # A different Square account: start over rather than mix two catalogs.
        _unlink(db, store_id)
        db.delete(conn)
        db.flush()
        conn = None
    if conn is None:
        conn = SquareConnection(store_id=store_id, merchant_id=data["merchant_id"], access_token="", refresh_token="")
        db.add(conn)
    square.save_tokens(conn, data)
    conn.merchant_name = square.merchant_name(data["access_token"], data["merchant_id"])
    db.commit()
    return RedirectResponse(back + "?connected=1", status_code=303)


@router.get("/locations")
def locations(store: Store = Depends(current_store), db: Session = Depends(get_db)):
    conn = _need(db, store)
    try:
        return square.list_locations(db, conn)
    except square.SquareError as e:
        _fail(e)


@router.post("/location")
def pick_location(data: PickLocation, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    if data.mode not in ("add", "replace"):
        raise HTTPException(422, "Choose add or replace.")
    conn = _need(db, store)
    try:
        locs = {l["id"]: l for l in square.list_locations(db, conn)}
    except square.SquareError as e:
        _fail(e)
    if data.location_id not in locs:
        raise HTTPException(404, "That location isn't in this Square account.")
    if data.mode == "replace":
        for s in db.query(Section).filter(Section.store_id == store.id).all():
            db.delete(s)
    elif conn.location_id and conn.location_id != data.location_id:
        _unlink(db, store.id)
    conn.location_id = data.location_id
    conn.location_name = locs[data.location_id]["name"]
    conn.sync_cursor = None
    db.commit()
    try:
        return square.sync(db, conn, full=True)
    except square.SquareError as e:
        _fail(e)


@router.post("/sync")
def sync_now(full: bool = False, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    conn = _need(db, store)
    try:
        return square.sync(db, conn, full=full)
    except square.SquareError as e:
        _fail(e)


def _unlink(db: Session, store_id: int):
    """Square items stay on the menu as ordinary items the owner can edit.
    Square's allergens become the item's own, so customers still see them."""
    for item in db.query(Item).filter(Item.store_id == store_id, Item.square_item_id.isnot(None)):
        item.square_item_id = None
        item.square_sold_out = False
        if item.square_allergens:
            item.allergens = customer_allergens(item.allergens, item.square_allergens)
        item.square_allergens = None
    for section in db.query(Section).filter(Section.store_id == store_id, Section.square_category_id.isnot(None)):
        section.square_category_id = None


@router.delete("")
def disconnect(store: Store = Depends(owner_store), db: Session = Depends(get_db)):
    conn = _need(db, store)
    square.revoke(conn)
    _unlink(db, store.id)
    db.delete(conn)
    db.commit()
    return {"connected": False}


def _sync_merchant(merchant_id: str):
    db = SessionLocal()
    try:
        for conn in db.query(SquareConnection).filter(SquareConnection.merchant_id == merchant_id,
                                                       SquareConnection.location_id.isnot(None)).all():
            try:
                square.sync(db, conn)
            except Exception:
                db.rollback()
    finally:
        db.close()


@router.post("/webhook")
async def webhook(request: Request, background: BackgroundTasks):
    raw = await request.body()
    url = os.environ.get("SQUARE_WEBHOOK_URL") or f"{public_url(request)}/api/square/webhook"
    if not square.webhook_signature_ok(raw, request.headers.get("x-square-hmacsha256-signature"), url):
        raise HTTPException(403, "Bad signature.")
    try:
        event = json.loads(raw)
    except ValueError:
        raise HTTPException(400, "Not JSON.")
    if event.get("type") == "catalog.version.updated" and event.get("merchant_id"):
        # After the response: Square wants a quick 200, and the sync blocks.
        background.add_task(_sync_merchant, event["merchant_id"])
    elif event.get("type") == "oauth.authorization.revoked" and event.get("merchant_id"):
        _revoked(event["merchant_id"])
    return {"ok": True}


def _revoked(merchant_id: str):
    """The shop turned Menu Control off from its Square account. Stop syncing,
    and ask the owner to connect again if they want it back. Their items
    stay on the menu, as with Disconnect."""
    db = SessionLocal()
    try:
        for conn in db.query(SquareConnection).filter(SquareConnection.merchant_id == merchant_id).all():
            conn.needs_reconnect = True
            conn.last_error = "Access was turned off from your Square account."
        db.commit()
    finally:
        db.close()
