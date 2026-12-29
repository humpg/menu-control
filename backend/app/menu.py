"""Menu rules shared by the editor, the templates, the TVs and the website:
what an item may hold, how a store's menu is serialized, and how a template
fills a new store.
"""
import json
import os
import re
from functools import lru_cache
from typing import Optional

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import or_
from sqlalchemy.orm import Session, object_session

from app.models import Item, Section, Store, Upload
from app.schedule import clean_days, clean_time, in_window, local_now

# The nine major US allergens, plus gluten and coconut, which shops get
# asked about most, and the three food dyes parents most often avoid. Keys
# are stored; labels are for display.
ALLERGENS = {
    "milk": "Milk", "eggs": "Eggs", "peanuts": "Peanuts", "tree_nuts": "Tree nuts",
    "wheat": "Wheat", "gluten": "Gluten", "soy": "Soy", "sesame": "Sesame",
    "fish": "Fish", "shellfish": "Shellfish", "coconut": "Coconut",
    "red_40": "Red 40", "yellow_5_6": "Yellow 5 & 6", "blue_1": "Blue 1",
}

# Bundled with the app: nothing is loaded from a font service.
FONTS = ("inter", "nunito", "carlito", "lora", "playfair", "merriweather", "montserrat", "gelasio")

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
MAX_PRICES = 6
MAX_TAGS = 8


class Price(BaseModel):
    label: str = Field("", max_length=20)
    amount: float = Field(ge=0, le=100000)

    @field_validator("label")
    @classmethod
    def _strip(cls, v):
        return v.strip()

    @field_validator("amount")
    @classmethod
    def _cents(cls, v):
        return round(v, 2)


def _clean_tags(v):
    out = []
    for t in v or []:
        t = str(t).strip()
        if not t:
            continue
        if len(t) > 20:
            raise ValueError("Tags can be up to 20 characters.")
        if t.lower() not in (x.lower() for x in out):
            out.append(t)
    if len(out) > MAX_TAGS:
        raise ValueError(f"Up to {MAX_TAGS} tags.")
    return out


def _clean_allergens(v):
    out = []
    for a in v or []:
        if a not in ALLERGENS:
            raise ValueError(f"Unknown allergen '{a}'.")
        if a not in out:
            out.append(a)
    return out


# An item is in one of these states. They're stored as switches
# (is_hidden, is_coming_soon, is_sold_out) and read in this order.
STATUSES = ("available", "sold_out", "coming_soon", "hidden")


def item_status(i) -> str:
    if i.is_hidden:
        return "hidden"
    if i.is_coming_soon:
        return "coming_soon"
    if i.is_sold_out:
        return "sold_out"
    return "available"


def set_status(item, status: str):
    item.is_hidden = status == "hidden"
    item.is_coming_soon = status == "coming_soon"
    item.is_sold_out = status == "sold_out"


class ItemFields(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=80)
    description: Optional[str] = Field(None, max_length=300)
    prices: Optional[list[Price]] = Field(None, max_length=MAX_PRICES)
    tags: Optional[list[str]] = None
    allergens: Optional[list[str]] = None
    is_sold_out: Optional[bool] = None
    is_hidden: Optional[bool] = None
    is_featured: Optional[bool] = None
    is_coming_soon: Optional[bool] = None
    calories: Optional[str] = Field(None, max_length=20)
    photo_upload_id: Optional[int] = None   # checked against the shop by the route
    name_alt: Optional[str] = Field(None, max_length=80)
    description_alt: Optional[str] = Field(None, max_length=300)
    status: Optional[str] = None            # sets the three switches at once

    @field_validator("name_alt", "description_alt")
    @classmethod
    def _alt(cls, v):
        return (v.strip() or None) if v is not None else None

    @field_validator("calories")
    @classmethod
    def _cal(cls, v):
        return (v.strip() or None) if v is not None else None

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        if v is not None and v not in STATUSES:
            raise ValueError("Status is available, sold_out, coming_soon or hidden.")
        return v

    @field_validator("tags")
    @classmethod
    def _tags(cls, v):
        return None if v is None else _clean_tags(v)

    @field_validator("allergens")
    @classmethod
    def _allergens(cls, v):
        return None if v is None else _clean_allergens(v)

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("A name is required.")
        return v

    @field_validator("description")
    @classmethod
    def _desc(cls, v):
        return (v.strip() or None) if v is not None else None


class SectionFields(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=60)
    description: Optional[str] = Field(None, max_length=200)
    is_hidden: Optional[bool] = None
    days: Optional[list[int]] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    name_alt: Optional[str] = Field(None, max_length=60)
    description_alt: Optional[str] = Field(None, max_length=200)

    @field_validator("name_alt", "description_alt")
    @classmethod
    def _alt(cls, v):
        return (v.strip() or None) if v is not None else None

    @field_validator("days")
    @classmethod
    def _days(cls, v):
        return clean_days(v)

    @field_validator("start_time", "end_time")
    @classmethod
    def _time(cls, v):
        return clean_time(v)

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("A name is required.")
        return v

    @field_validator("description")
    @classmethod
    def _desc(cls, v):
        return (v.strip() or None) if v is not None else None


def apply_item(item: Item, fields: ItemFields):
    data = fields.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is None:
        del data["name"]
    if "prices" in data and data["prices"] is not None:
        data["prices"] = [p if isinstance(p, dict) else p.model_dump() for p in data["prices"]]
    status = data.pop("status", None)
    for k, v in data.items():
        if v is None and k in ("prices", "tags", "allergens", "is_sold_out", "is_hidden", "is_featured", "is_coming_soon"):
            continue
        setattr(item, k, v)
    # Sold out and coming soon can't both be on: the one just switched on wins.
    if data.get("is_sold_out"):
        item.is_coming_soon = False
    elif data.get("is_coming_soon"):
        item.is_sold_out = False
    if status:
        set_status(item, status)


def apply_section(section: Section, fields: SectionFields):
    data = fields.model_dump(exclude_unset=True)
    for k, v in data.items():
        if v is None and k in ("name", "is_hidden"):
            continue
        setattr(section, k, v)


# ── Serializing ──────────────────────────────────────────────────────────

def item_out(i: Item) -> dict:
    return {
        "id": i.id, "section_id": i.section_id, "name": i.name, "description": i.description,
        "prices": i.prices or [], "tags": i.tags or [], "allergens": i.allergens or [],
        "is_sold_out": i.is_sold_out, "is_hidden": i.is_hidden, "is_featured": i.is_featured,
        "is_coming_soon": bool(i.is_coming_soon), "status": item_status(i), "calories": i.calories,
        "photo_upload_id": i.photo_upload_id, "photo": photo_url(i), "name_alt": i.name_alt, "description_alt": i.description_alt,
        "position": i.position, "square_item_id": i.square_item_id, "square_sold_out": bool(i.square_sold_out),
        "square_allergens": i.square_allergens or [],
    }


def customer_allergens(own, from_square) -> list[str]:
    """What customers see an item contains: the owner's own ticks, in the
    owner's order, then any of Square's the owner hasn't ticked."""
    own = list(own or [])
    return own + [a for a in from_square or [] if a not in own]


def section_out(s: Section, items) -> dict:
    return {"id": s.id, "name": s.name, "description": s.description, "is_hidden": s.is_hidden,
            "days": s.days, "start_time": s.start_time, "end_time": s.end_time,
            "name_alt": s.name_alt, "description_alt": s.description_alt,
            "position": s.position, "items": [item_out(i) for i in items]}


def photo_url(i: Item) -> Optional[str]:
    up = i.photo
    return f"/media/{up.filename}" if up and up.store_id == i.store_id else None


def logo_url(store: Store) -> Optional[str]:
    if not store.logo_upload_id:
        return None
    up = object_session(store).get(Upload, store.logo_upload_id)
    return f"/media/{up.filename}" if up and up.store_id == store.id else None


def store_out(store: Store) -> dict:
    return {"name": store.name, "public_id": store.public_id, "template": store.template,
            "theme": store.theme or {}, "logo": logo_url(store), "logo_upload_id": store.logo_upload_id,
            "timezone": store.timezone, "sold_out_display": store.sold_out_display, "version": store.version,
            "show_calories": bool(store.show_calories), "alt_language": store.alt_language}


def editor_menu(db: Session, store: Store) -> dict:
    """Everything, hidden and sold-out included: what the owner edits."""
    sections = db.query(Section).filter(Section.store_id == store.id).order_by(Section.position, Section.id).all()
    items = db.query(Item).filter(Item.store_id == store.id).order_by(Item.position, Item.id).all()
    by_section = {}
    for i in items:
        by_section.setdefault(i.section_id, []).append(i)
    return {"store": store_out(store), "sections": [section_out(s, by_section.get(s.id, [])) for s in sections]}


def public_menu(db: Session, store: Store, location=None) -> dict:
    """What customers see on a TV or the website: hidden sections and items
    left out, sold-out items left out or marked, as the store chooses.
    No internal ids beyond what the renderer needs to key rows."""
    menu = editor_menu(db, store)
    hide_sold_out = store.sold_out_display == "hide"
    calories = bool(store.show_calories)
    # At a location other than the primary, the marks and any prices of its
    # own come from ItemState (app/locations.py); Square's mark is the
    # primary's.
    elsewhere = location is not None and not location.is_primary
    states = {}
    if elsewhere:
        from app.models import ItemState
        states = {st.item_id: st for st in db.query(ItemState).filter(ItemState.location_id == location.id)}
    now = local_now(store.timezone)
    windows = {s.id: s for s in db.query(Section).filter(Section.store_id == store.id,
                                                          or_(Section.days.isnot(None), Section.start_time.isnot(None),
                                                              Section.end_time.isnot(None)))}
    sections = []
    for s in menu["sections"]:
        if s["is_hidden"]:
            continue
        # Out of its hours (a breakfast menu at lunchtime): not shown.
        if s["id"] in windows and not in_window(windows[s["id"]], now):
            continue
        # Sold out to customers: Menu Control's own switch, or Square's mark.
        # Coming soon wins over both: it's on the menu, marked as not yet.
        items = []
        for i in s["items"]:
            prices = i["prices"]
            if elsewhere:
                st = states.get(i["id"])
                status = st.status if st else "available"
                soon, sold, hidden = status == "coming_soon", status == "sold_out", status == "hidden"
                if st and st.price_override:
                    prices = st.price_override
            else:
                soon = i["is_coming_soon"]
                sold = not soon and (i["is_sold_out"] or i["square_sold_out"])
                hidden = i["is_hidden"]
            if hidden or (hide_sold_out and sold):
                continue
            items.append({**{k: i[k] for k in ("id", "name", "description", "tags", "is_featured",
                                               "photo", "name_alt", "description_alt")},
                          "allergens": customer_allergens(i["allergens"], i["square_allergens"]),
                          "prices": prices, "is_sold_out": sold, "is_coming_soon": soon,
                          "calories": i["calories"] if calories else None})
        sections.append({"id": s["id"], "name": s["name"], "description": s["description"],
                         "name_alt": s["name_alt"], "description_alt": s["description_alt"], "items": items})
    st = menu["store"]
    return {"store": {"name": st["name"], "theme": st["theme"], "logo": st["logo"],
                      "sold_out_display": st["sold_out_display"], "alt_language": st["alt_language"]},
            "version": store.version, "sections": sections, "allergen_labels": ALLERGENS}


# ── Templates ────────────────────────────────────────────────────────────

_TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), "templates")
TEMPLATE_ORDER = ("ice_cream", "coffee", "bakery", "cheesesteak", "blank")


@lru_cache(maxsize=None)
def load_template(key: str) -> dict:
    if key not in TEMPLATE_ORDER:
        raise KeyError(key)
    with open(os.path.join(_TEMPLATE_DIR, f"{key}.json")) as f:
        return json.load(f)


def template_list() -> list[dict]:
    return [{k: load_template(key)[k] for k in ("key", "label", "blurb")} for key in TEMPLATE_ORDER]


def fill_from_template(db: Session, store: Store, key: str):
    t = load_template(key)
    store.template = key
    store.theme = dict(t["theme"])
    fill_sections(db, store, t["sections"])


def fill_sections(db: Session, store: Store, sections: list[dict]):
    """Add sections and items written the way the templates are."""
    for spos, s in enumerate(sections):
        section = Section(store_id=store.id, name=s["name"], description=s.get("description"), position=spos)
        db.add(section)
        db.flush()
        for ipos, it in enumerate(s["items"]):
            fields = ItemFields(name=it["name"], description=it.get("description"), prices=it.get("prices", []),
                                tags=it.get("tags", []), allergens=it.get("allergens", []),
                                is_featured=it.get("featured", False), status=it.get("status"))
            item = Item(store_id=store.id, section_id=section.id, position=ipos)
            apply_item(item, fields)
            db.add(item)
