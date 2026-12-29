"""A brand's locations, and what an item is at each one.

The primary location is the shop as it was before there were locations:
its sold-out, coming-soon and hidden marks are the Item's own columns
(menu.set_status), so a one-shop brand works exactly as before and none of
its data moves. Every other location keeps its marks, and any price of its
own, in ItemState; no row means "available, at the menu's prices".
"""
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.menu import STATUSES, item_status, set_status
from app.models import Item, ItemState, Location, Store, new_public_id

MAX_LOCATIONS = 25


def primary_location(db: Session, store: Store) -> Location:
    """The store's primary location, made if it doesn't exist yet. It takes
    the store's own public id, so website menus already embedded keep
    working."""
    loc = db.query(Location).filter(Location.store_id == store.id, Location.is_primary.is_(True)).first()
    if loc is None:
        taken = db.query(Location).filter(Location.public_id == store.public_id).first()
        loc = Location(store_id=store.id, name=store.name, is_primary=True, position=0,
                       public_id=new_public_id() if taken else store.public_id)
        db.add(loc)
        db.flush()
    return loc


def ensure_locations():
    """At start-up: every store gets its primary location. Safe to run
    any number of times."""
    db = SessionLocal()
    try:
        have = {sid for (sid,) in db.query(Location.store_id).filter(Location.is_primary.is_(True))}
        for store in db.query(Store).filter(~Store.id.in_(have) if have else True):
            primary_location(db, store)
        db.commit()
    finally:
        db.close()


def location_of(db: Session, store: Store, location_id) -> Location:
    """A location of this store (404 for anyone else's), or the primary."""
    if location_id is None:
        return primary_location(db, store)
    loc = db.get(Location, location_id)
    if loc is None or loc.store_id != store.id:
        from fastapi import HTTPException
        raise HTTPException(404, "Not found.")
    return loc


def states_for(db: Session, location: Location) -> dict:
    if location.is_primary:
        return {}
    return {s.item_id: s for s in db.query(ItemState).filter(ItemState.location_id == location.id)}


def status_at(item: Item, location: Location, states: dict) -> str:
    if location.is_primary:
        return item_status(item)
    st = states.get(item.id)
    return st.status if st else "available"


def set_status_at(db: Session, item: Item, location: Location, status: str):
    if status not in STATUSES:
        raise ValueError(status)
    if location.is_primary:
        set_status(item, status)
        return
    _state(db, item, location).status = status


def set_prices_at(db: Session, item: Item, location: Location, prices):
    """Prices of the location's own, or None for the menu's."""
    _state(db, item, location).price_override = prices


def _state(db: Session, item: Item, location: Location) -> ItemState:
    """The item's row at the location, made if needed. Flushed at once, so
    a second change in the same request finds it rather than making a
    duplicate (the session doesn't autoflush)."""
    st = db.query(ItemState).filter(ItemState.location_id == location.id, ItemState.item_id == item.id).first()
    if st is None:
        st = ItemState(store_id=item.store_id, location_id=location.id, item_id=item.id, status="available")
        db.add(st)
        db.flush()
    return st


def location_out(loc: Location) -> dict:
    return {"id": loc.id, "name": loc.name, "public_id": loc.public_id, "is_primary": loc.is_primary,
            "position": loc.position}
