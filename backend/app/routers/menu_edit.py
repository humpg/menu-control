"""The owner's menu editor: the store's settings, sections and items.

Every route takes the store from the session (`current_store`) and reaches
rows by id only through `owned()`, so an id from another store answers 404.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.auth import current_store, owned
from app.db import get_db
from app.menu import (ItemFields, SectionFields, apply_item, apply_section, editor_menu,
                      item_out, section_out, store_out)
from app.models import Item, Section, Store, Upload
from app import billing, menu_import

router = APIRouter(prefix="/api", tags=["menu"])

MAX_SECTIONS = 40
MAX_ITEMS_PER_SECTION = 150


class StoreFields(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=80)
    sold_out_display: Optional[str] = None
    timezone: Optional[str] = Field(None, max_length=64)
    show_calories: Optional[bool] = None
    alt_language: Optional[str] = Field(None, max_length=24)   # "" turns it off

    @field_validator("sold_out_display")
    @classmethod
    def _sod(cls, v):
        if v is not None and v not in ("strike", "hide"):
            raise ValueError("Choose 'strike' or 'hide'.")
        return v

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v):
        if v is None:
            return v
        from zoneinfo import ZoneInfo
        try:
            ZoneInfo(v)
        except Exception:
            raise ValueError("Unknown time zone.")
        return v


class NewSection(SectionFields):
    name: str = Field(min_length=1, max_length=60)


class NewItem(ItemFields):
    section_id: int
    name: str = Field(min_length=1, max_length=80)


class Order(BaseModel):
    ids: list[int] = Field(max_length=500)


class MoveItem(BaseModel):
    section_id: int
    position: Optional[int] = None


def _next_position(db, model, **filters) -> int:
    q = db.query(model)
    for k, v in filters.items():
        q = q.filter(getattr(model, k) == v)
    last = q.order_by(model.position.desc()).first()
    return (last.position + 1) if last else 0


def _reorder(rows, ids):
    by_id = {r.id: r for r in rows}
    if sorted(ids) != sorted(by_id):
        raise HTTPException(400, "The order must list each one exactly once.")
    for pos, rid in enumerate(ids):
        if by_id[rid].position != pos:
            by_id[rid].position = pos


@router.get("/menu")
def get_menu(store: Store = Depends(current_store), db: Session = Depends(get_db)):
    return editor_menu(db, store)


@router.patch("/store")
def update_store(data: StoreFields, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    for k, v in data.model_dump(exclude_unset=True).items():
        if k == "alt_language":
            if (v or "").strip() and (v or "").strip() != (store.alt_language or ""):
                billing.require_pro(db, store, "A second language")
            store.alt_language = (v or "").strip() or None
        elif v is not None:
            setattr(store, k, v.strip() if k == "name" else v)
    db.commit()
    return store_out(store)


# ── Sections ─────────────────────────────────────────────────────────────

@router.post("/sections")
def create_section(data: NewSection, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    if db.query(Section).filter(Section.store_id == store.id).count() >= MAX_SECTIONS:
        raise HTTPException(400, f"A menu can have up to {MAX_SECTIONS} sections.")
    _check_pro_section(db, store, data)
    s = Section(store_id=store.id, name=data.name, position=_next_position(db, Section, store_id=store.id))
    apply_section(s, data)
    db.add(s)
    db.commit()
    return section_out(s, [])


@router.patch("/sections/{section_id}")
def update_section(section_id: int, data: SectionFields, store: Store = Depends(current_store),
                   db: Session = Depends(get_db)):
    s = owned(db, Section, section_id, store)
    _check_pro_section(db, store, data, s)
    apply_section(s, data)
    db.commit()
    return section_out(s, s.items)


def _adds(f: dict, row, keys) -> bool:
    """Whether this change sets any of `keys` to something new and not
    empty. Sending back what's already there, or clearing, isn't adding:
    the editor sends every field on each save, so a shop that has left Pro
    can still edit what it set up."""
    return any(f.get(k) and f.get(k) != (getattr(row, k, None) if row is not None else None) for k in keys)


def _check_pro_section(db, store, data, section=None):
    """Hours or days for a section, or its second-language words, need Pro.
    Clearing them doesn't."""
    f = data.model_dump(exclude_unset=True)
    if _adds(f, section, ("days", "start_time", "end_time")):
        billing.require_pro(db, store, "Showing a section only at certain times")
    if _adds(f, section, ("name_alt", "description_alt")):
        billing.require_pro(db, store, "A second language")


@router.delete("/sections/{section_id}")
def delete_section(section_id: int, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    s = owned(db, Section, section_id, store)
    db.delete(s)
    db.commit()
    return {"ok": True}


@router.post("/sections/order")
def order_sections(data: Order, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    _reorder(db.query(Section).filter(Section.store_id == store.id).all(), data.ids)
    db.commit()
    return editor_menu(db, store)


@router.post("/sections/{section_id}/items/order")
def order_items(section_id: int, data: Order, store: Store = Depends(current_store),
                db: Session = Depends(get_db)):
    s = owned(db, Section, section_id, store)
    _reorder(s.items, data.ids)
    db.commit()
    return editor_menu(db, store)


# ── Items ────────────────────────────────────────────────────────────────

@router.post("/items")
def create_item(data: NewItem, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    s = owned(db, Section, data.section_id, store)
    if len(s.items) >= MAX_ITEMS_PER_SECTION:
        raise HTTPException(400, f"A section can have up to {MAX_ITEMS_PER_SECTION} items.")
    _check_photo(db, store, data)
    item = Item(store_id=store.id, section_id=s.id, position=_next_position(db, Item, section_id=s.id))
    apply_item(item, data)
    db.add(item)
    db.commit()
    db.refresh(item)            # loads the photo for the answer
    return item_out(item)


@router.patch("/items/{item_id}")
def update_item(item_id: int, data: ItemFields, store: Store = Depends(current_store),
                db: Session = Depends(get_db)):
    item = owned(db, Item, item_id, store)
    if item.square_item_id and data.model_dump(exclude_unset=True).keys() & {"name", "description", "prices"}:
        raise HTTPException(409, "This item comes from Square. Change its name, description and prices in Square.")
    _check_photo(db, store, data, item)
    apply_item(item, data)
    db.commit()
    db.refresh(item)            # loads the photo for the answer
    return item_out(item)


def _check_photo(db, store, data, item=None):
    """A photo must be one of this shop's own pictures (not a video).
    Adding one, or second-language words, needs Pro; removing doesn't."""
    f = data.model_dump(exclude_unset=True)
    if _adds(f, item, ("name_alt", "description_alt")):
        billing.require_pro(db, store, "A second language")
    pid = f.get("photo_upload_id")
    if _adds(f, item, ("photo_upload_id",)):
        billing.require_pro(db, store, "An item photo")
    if pid is not None and owned(db, Upload, pid, store).kind != "image":
        raise HTTPException(400, "Use a photo for an item, not a video.")


@router.post("/items/{item_id}/move")
def move_item(item_id: int, data: MoveItem, store: Store = Depends(current_store),
              db: Session = Depends(get_db)):
    item = owned(db, Item, item_id, store)
    target = owned(db, Section, data.section_id, store)
    siblings = [i for i in target.items if i.id != item.id]
    pos = len(siblings) if data.position is None else max(0, min(data.position, len(siblings)))
    siblings.insert(pos, item)
    item.section_id = target.id
    for p, i in enumerate(siblings):
        if i.position != p:
            i.position = p
    db.commit()
    return editor_menu(db, store)


@router.delete("/items/{item_id}")
def delete_item(item_id: int, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    item = owned(db, Item, item_id, store)
    if item.square_item_id:
        raise HTTPException(409, "This item comes from Square. Hide it here, or remove it in Square.")
    db.delete(item)
    db.commit()
    return {"ok": True}


class ImportIn(BaseModel):
    format: str
    text: str = Field(max_length=menu_import.MAX_BYTES)
    mode: str = "add"           # add | replace
    dry_run: bool = True


@router.post("/menu/import")
def import_menu(data: ImportIn, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    """Check a CSV or JSON menu file and, unless it's a dry run, write it.
    The dashboard always does a dry run first and shows the preview."""
    if data.mode not in ("add", "replace"):
        raise HTTPException(422, "Choose add or replace.")
    try:
        parsed, problems = menu_import.parse(data.text, data.format)
        out = {"preview": menu_import.summary(parsed), "problems": problems[:50], "problem_count": len(problems)}
        if data.dry_run or problems:
            return {**out, "imported": False}
        menu_import.apply(db, store, parsed, data.mode)
    except menu_import.ImportProblem as e:
        raise HTTPException(400, str(e))
    return {**out, "imported": True}
