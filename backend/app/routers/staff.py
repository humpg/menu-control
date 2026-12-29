"""Staff quick controls: a link and a PIN the owner shares with the crew.

A phone that opens the link and enters the PIN gets a staff session, which
can set an item's status (available, sold out, coming soon, or hidden) and
feature it (or not); and, only if the owner allows it, add a new item with
a name, one price and allergens. It can't edit the menu, see settings, or reach any owner route:
staff sessions live in their own table and only `current_staff` reads it.
"""
import secrets
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy.orm import Session

from app.auth import RateLimiter, _bearer, client_ip, current_store, hash_password, owned, token_hash, verify_password
from app.db import get_db
from app.menu import STATUSES, ItemFields, apply_item, editor_menu, item_status, set_status
from app.locations import location_of, primary_location, set_status_at, states_for, status_at
from app.models import Item, Location, Section, StaffLink, StaffSession, Store

router = APIRouter(prefix="/api", tags=["staff"])

# How long a phone stays unlocked after the PIN, per the store's setting.
# "pin" has no clock: the phone stays in until the owner changes the PIN or
# the link, or turns it off, which signs every phone out (_revoke).
UNLOCK_FOR = {"pin": timedelta(days=3650), "30d": timedelta(days=30), "12h": timedelta(hours=12)}
# Four digits is 10,000 PINs; ten tries per phone and thirty per link every
# 15 minutes puts guessing one at weeks, and the owner can change it.
unlock_limiter = RateLimiter(limit=10, window=15 * 60)
unlock_link_limiter = RateLimiter(limit=30, window=15 * 60)
add_limiter = RateLimiter(limit=40, window=60 * 60)            # items added per shop per hour
MAX_ITEMS_PER_SECTION = 150


class PinIn(BaseModel):
    pin: str

    @field_validator("pin")
    @classmethod
    def _digits(cls, v):
        v = (v or "").strip()
        if not (v.isdigit() and 4 <= len(v) <= 8):
            raise ValueError("The PIN is 4 to 8 digits.")
        return v


class StaffChange(BaseModel):
    # Anything else in the body is refused, not ignored, so a phone can
    # never be talked into renaming or re-pricing an item.
    model_config = ConfigDict(extra="forbid")
    is_sold_out: Optional[bool] = None
    is_featured: Optional[bool] = None
    status: Optional[str] = None            # available | sold_out | coming_soon | hidden

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        if v is not None and v not in STATUSES:
            raise ValueError("Status is available, sold_out, coming_soon or hidden.")
        return v


class StaffNewItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    section_id: int
    name: str = Field(min_length=1, max_length=80)
    price: Optional[float] = Field(None, ge=0, le=100000)
    allergens: list[str] = []
    is_featured: bool = False
    status: str = "available"

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        if v not in ("available", "coming_soon"):
            raise ValueError("A new item is available or coming soon.")
        return v


def _revoke(db, link):
    db.query(StaffSession).filter(StaffSession.link_id == link.id).delete()


# ── The owner's side ─────────────────────────────────────────────────────

@router.get("/staff-link")
def get_link(store: Store = Depends(current_store), db: Session = Depends(get_db)):
    link = db.query(StaffLink).filter(StaffLink.store_id == store.id).first()
    if not link:
        return {"enabled": False}
    phones = db.query(StaffSession).filter(StaffSession.link_id == link.id,
                                           StaffSession.expires_at > datetime.utcnow()).count()
    return {"enabled": True, "token": link.token, "phones": phones, "created_at": link.created_at.isoformat() + "Z",
            "unlock": store.staff_unlock, "can_add": bool(store.staff_can_add)}


@router.post("/staff-link")
def set_link(data: PinIn, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    """Turn the link on, or replace it: a new address and the given PIN.
    Every phone using the old one is signed out."""
    link = db.query(StaffLink).filter(StaffLink.store_id == store.id).first()
    if link:
        _revoke(db, link)
        link.token = secrets.token_urlsafe(18)
        link.pin_hash = hash_password(data.pin)
        link.created_at = datetime.utcnow()
    else:
        link = StaffLink(store_id=store.id, token=secrets.token_urlsafe(18), pin_hash=hash_password(data.pin))
        db.add(link)
    db.commit()
    return {"enabled": True, "token": link.token, "phones": 0, "created_at": link.created_at.isoformat() + "Z",
            "unlock": store.staff_unlock, "can_add": bool(store.staff_can_add)}


class UnlockIn(BaseModel):
    unlock: str

    @field_validator("unlock")
    @classmethod
    def _u(cls, v):
        if v not in UNLOCK_FOR:
            raise ValueError("Choose pin, 30d or 12h.")
        return v


def _unlock(db, store_id) -> str:
    return db.get(Store, store_id).staff_unlock or "pin"


@router.put("/staff-link/unlock")
def set_unlock(data: UnlockIn, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    """Change how long phones stay unlocked. Phones already unlocked follow
    the new rule from when they unlocked, so shortening it can sign some
    out straight away."""
    store.staff_unlock = data.unlock
    link = db.query(StaffLink).filter(StaffLink.store_id == store.id).first()
    if link:
        for s in db.query(StaffSession).filter(StaffSession.link_id == link.id):
            s.expires_at = s.created_at + UNLOCK_FOR[data.unlock]
    db.commit()
    return {"unlock": store.staff_unlock}


class AddingIn(BaseModel):
    can_add: bool


@router.put("/staff-link/adding")
def set_adding(data: AddingIn, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    store.staff_can_add = data.can_add
    db.commit()
    return {"can_add": store.staff_can_add}


@router.delete("/staff-link")
def delete_link(store: Store = Depends(current_store), db: Session = Depends(get_db)):
    link = db.query(StaffLink).filter(StaffLink.store_id == store.id).first()
    if link:
        _revoke(db, link)
        db.delete(link)
        db.commit()
    return {"enabled": False}


# ── The phone's side ─────────────────────────────────────────────────────

@router.get("/staff/{token}")
def link_info(token: str, db: Session = Depends(get_db)):
    """Just enough for the PIN screen to say whose controls these are."""
    link = db.query(StaffLink).filter(StaffLink.token == token).first()
    if not link:
        raise HTTPException(404, "This staff link has been changed or turned off. Ask for the new one.")
    return {"store_name": db.get(Store, link.store_id).name}


@router.post("/staff/{token}/unlock")
def unlock(token: str, data: PinIn, request: Request, db: Session = Depends(get_db)):
    if not (unlock_limiter.hit(f"{token}:{client_ip(request)}") and unlock_link_limiter.hit(token)):
        raise HTTPException(429, "Too many tries. Wait 15 minutes, or ask the owner.")
    link = db.query(StaffLink).filter(StaffLink.token == token).first()
    if not link:
        raise HTTPException(404, "This staff link has been changed or turned off. Ask for the new one.")
    if not verify_password(data.pin, link.pin_hash):
        raise HTTPException(401, "That PIN isn't right.")
    raw = secrets.token_urlsafe(32)
    now = datetime.utcnow()
    db.add(StaffSession(link_id=link.id, store_id=link.store_id, token_hash=token_hash(raw), created_at=now,
                        last_used_at=now, expires_at=now + UNLOCK_FOR[_unlock(db, link.store_id)]))
    db.commit()
    return {"token": raw, "store_name": db.get(Store, link.store_id).name}


def staff_session(request: Request, db: Session = Depends(get_db)) -> StaffSession:
    raw = _bearer(request)
    sess = db.query(StaffSession).filter(StaffSession.token_hash == token_hash(raw)).first() if raw else None
    if sess is None or sess.expires_at < datetime.utcnow():
        raise HTTPException(401, "Enter the PIN again.")
    return sess


def current_staff(sess: StaffSession = Depends(staff_session), db: Session = Depends(get_db)) -> Store:
    return db.get(Store, sess.store_id)


def _at(db, sess) -> tuple:
    """The phone's store and the location it's at (the primary if none)."""
    store = db.get(Store, sess.store_id)
    return store, location_of(db, store, sess.location_id) if sess.location_id else primary_location(db, store)


def _flags(item, loc, states) -> dict:
    status = status_at(item, loc, states)
    return {"id": item.id, "name": item.name, "is_featured": item.is_featured, "status": status,
            "is_sold_out": status == "sold_out", "is_coming_soon": status == "coming_soon", "is_hidden": status == "hidden",
            "square_sold_out": bool(item.square_sold_out) if loc.is_primary else False}


@router.get("/staff-menu")
def staff_menu(sess: StaffSession = Depends(staff_session), db: Session = Depends(get_db)):
    store, loc = _at(db, sess)
    states = states_for(db, loc)
    sections = db.query(Section).filter(Section.store_id == store.id).order_by(Section.position, Section.id).all()
    items = db.query(Item).filter(Item.store_id == store.id).order_by(Item.position, Item.id).all()
    by_section = {}
    for i in items:
        by_section.setdefault(i.section_id, []).append(i)
    locations = db.query(Location).filter(Location.store_id == store.id).order_by(Location.position, Location.id).all()
    db.commit()                     # primary_location may have just been made
    return {
        "store": {"name": store.name, "can_add": bool(store.staff_can_add),
                  "color": (store.theme or {}).get("primary")},
        "location": {"id": loc.id, "name": loc.name},
        "locations": [{"id": l.id, "name": l.name} for l in locations] if len(locations) > 1 else [],
        "sections": [{"id": s.id, "name": s.name, "items": [_flags(i, loc, states) for i in by_section.get(s.id, [])]}
                     for s in sections],
    }


class WhereIn(BaseModel):
    location_id: int


@router.post("/staff-location")
def staff_location(data: WhereIn, sess: StaffSession = Depends(staff_session), db: Session = Depends(get_db)):
    """Which of the brand's locations this phone is at."""
    store = db.get(Store, sess.store_id)
    loc = location_of(db, store, data.location_id)
    sess.location_id = loc.id
    db.commit()
    return {"id": loc.id, "name": loc.name}


@router.patch("/staff-items/{item_id}")
def staff_change(item_id: int, data: StaffChange, sess: StaffSession = Depends(staff_session), db: Session = Depends(get_db)):
    store, loc = _at(db, sess)
    item = owned(db, Item, item_id, store)
    change = data.model_dump(exclude_unset=True)
    if change.get("is_featured") is not None:
        item.is_featured = change["is_featured"]          # featured is the brand's, at every location
    if change.get("status"):
        set_status_at(db, item, loc, change["status"])
    elif change.get("is_sold_out") is not None:
        # Older phones send only this. Sold out, or back on.
        set_status_at(db, item, loc, "sold_out" if change["is_sold_out"] else "available")
    db.commit()
    out = _flags(item, loc, states_for(db, loc))
    return {k: out[k] for k in ("id", "is_sold_out", "is_featured", "is_coming_soon", "is_hidden", "status")}


@router.post("/staff-items")
def staff_add(data: StaffNewItem, sess: StaffSession = Depends(staff_session), db: Session = Depends(get_db)):
    """Add an item from a staff phone: only when the owner allows it, only
    into one of the shop's own sections, and only a name, one price,
    allergens, featured, and available or coming soon."""
    store, loc = _at(db, sess)
    if not store.staff_can_add:
        raise HTTPException(403, "Adding items from this phone is turned off. Ask the owner.")
    section = owned(db, Section, data.section_id, store)
    if len(section.items) >= MAX_ITEMS_PER_SECTION:
        raise HTTPException(400, f"A section can have up to {MAX_ITEMS_PER_SECTION} items.")
    if not add_limiter.hit(str(store.id)):
        raise HTTPException(429, "That's a lot of new items. Try again in a while, or ask the owner.")
    try:
        fields = ItemFields(name=data.name, allergens=data.allergens, is_featured=data.is_featured,
                            status=data.status if loc.is_primary else "available",
                            prices=[{"label": "", "amount": data.price}] if data.price is not None else [])
    except ValidationError as e:
        raise HTTPException(422, e.errors()[0]["msg"].replace("Value error, ", ""))
    last = db.query(Item).filter(Item.section_id == section.id).order_by(Item.position.desc()).first()
    item = Item(store_id=store.id, section_id=section.id, position=(last.position + 1) if last else 0)
    apply_item(item, fields)
    db.add(item)
    db.flush()
    if not loc.is_primary and data.status != "available":
        set_status_at(db, item, loc, data.status)
    db.commit()
    return _flags(item, loc, states_for(db, loc))
