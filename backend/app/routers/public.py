"""Read-only menu for TVs and websites, keyed by the store's public id.

Answers with an ETag of the store's version and the sections on show, so a
TV or a website asking "anything new?" every few seconds gets a 304 with no
body until something actually changes, including a breakfast section going
off at 11 with nothing written.
"""
import hashlib

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.menu import public_menu
from app.models import Location, Store

router = APIRouter(prefix="/api/public", tags=["public"])


def menu_etag(store: Store, menu: dict, location_id=None) -> str:
    shown = ",".join(str(s["id"]) for s in menu["sections"])
    return f'"m{store.id}-l{location_id or 0}-v{store.version}-{hashlib.sha256(shown.encode()).hexdigest()[:10]}"'


@router.get("/menu/{public_id}")
def menu(public_id: str, request: Request, db: Session = Depends(get_db)):
    # A location's own id; or a store's, which is its primary location's.
    location = db.query(Location).filter(Location.public_id == public_id).first()
    store = db.get(Store, location.store_id) if location else db.query(Store).filter(Store.public_id == public_id).first()
    if store is None:
        raise HTTPException(404, "No menu here.")
    body = public_menu(db, store, location)
    etag = menu_etag(store, body, location.id if location else None)
    headers = {"ETag": etag, "Cache-Control": "no-cache"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return JSONResponse(body, headers=headers)
