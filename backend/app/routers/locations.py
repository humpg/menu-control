"""A brand's locations (app/locations.py): list, add, rename, remove, and
the marks and prices of each item at one of them."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app import billing
from app.auth import current_store, owned
from app.db import get_db
from app.locations import (MAX_LOCATIONS, location_of, location_out, primary_location, set_prices_at, set_status_at,
                           states_for, status_at)
from app.menu import STATUSES, Price
from app.models import Item, Location, Screen, StaffSession, Store

router = APIRouter(prefix="/api", tags=["locations"])


class LocationIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)

    @field_validator("name")
    @classmethod
    def _n(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("Give the location a name.")
        return v


@router.get("/locations")
def list_locations(store: Store = Depends(current_store), db: Session = Depends(get_db)):
    primary_location(db, store)
    db.commit()
    rows = db.query(Location).filter(Location.store_id == store.id).order_by(Location.position, Location.id).all()
    return [location_out(l) for l in rows]


@router.post("/locations")
def add_location(data: LocationIn, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    primary_location(db, store)
    count = db.query(Location).filter(Location.store_id == store.id).count()
    if count >= MAX_LOCATIONS:
        raise HTTPException(400, f"Up to {MAX_LOCATIONS} locations.")
    billing.require_pro(db, store, "A second location")
    loc = Location(store_id=store.id, name=data.name, position=count)
    db.add(loc)
    db.commit()
    billing.sync_quantity(db, store)
    return location_out(loc)


@router.patch("/locations/{location_id}")
def rename_location(location_id: int, data: LocationIn, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    loc = owned(db, Location, location_id, store)
    loc.name = data.name
    db.commit()
    return location_out(loc)


@router.delete("/locations/{location_id}")
def remove_location(location_id: int, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    """Its screens and staff phones move to the primary location; its marks
    and prices go with it. The primary can't be removed."""
    loc = owned(db, Location, location_id, store)
    if loc.is_primary:
        raise HTTPException(400, "This is your main location. Rename it instead.")
    db.query(Screen).filter(Screen.location_id == loc.id).update({Screen.location_id: None})
    db.query(StaffSession).filter(StaffSession.location_id == loc.id).update({StaffSession.location_id: None})
    db.delete(loc)
    db.commit()
    billing.sync_quantity(db, store)
    return {"ok": True}


# ── Items at a location ──────────────────────────────────────────────────

@router.get("/locations/{location_id}/items")
def location_items(location_id: int, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    loc = owned(db, Location, location_id, store)
    states = states_for(db, loc)
    items = db.query(Item).filter(Item.store_id == store.id).all()
    return {str(i.id): {"status": status_at(i, loc, states),
                        "prices": (states[i.id].price_override if i.id in states else None)} for i in items}


class ItemAt(BaseModel):
    status: Optional[str] = None
    prices: Optional[list[Price]] = Field(None, max_length=6)
    own_prices: Optional[bool] = None       # False: back to the menu's prices

    @field_validator("status")
    @classmethod
    def _s(cls, v):
        if v is not None and v not in STATUSES:
            raise ValueError("Status is available, sold_out, coming_soon or hidden.")
        return v


@router.put("/locations/{location_id}/items/{item_id}")
def set_item_at(location_id: int, item_id: int, data: ItemAt, store: Store = Depends(current_store),
                db: Session = Depends(get_db)):
    loc = owned(db, Location, location_id, store)
    item = owned(db, Item, item_id, store)
    if data.status:
        set_status_at(db, item, loc, data.status)
    if data.own_prices is not None or data.prices is not None:
        if loc.is_primary:
            raise HTTPException(400, "The main location uses the menu's own prices. Change them on the item.")
        own = data.own_prices if data.own_prices is not None else True
        if own and data.prices:
            current = (states_for(db, loc).get(item.id) or None)
            if [p.model_dump() for p in data.prices] != (current.price_override if current else None):
                billing.require_pro(db, store, "Prices for one location")
        set_prices_at(db, item, loc, [p.model_dump() for p in data.prices] if own and data.prices else None)
    db.commit()
    states = states_for(db, loc)
    return {"status": status_at(item, loc, states), "prices": states[item.id].price_override if item.id in states else None}
