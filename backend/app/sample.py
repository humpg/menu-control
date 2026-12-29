"""The sample shops: made-up stores that the front page demo and the
sample website show, so a visitor sees a real live menu before signing up.

Each is created at start-up when its menu id is set and no store has that
id yet:
  SAMPLE_MENU_ID   the ice cream shop (also the sample website's menu)
  SAMPLE_MENUS     the others, as  key=menu_id,key=menu_id  (cafe)
They have no owner, so nobody can sign in to them or change them. Each
start-up rebuilds their menus from SAMPLES below, in their template's look.
"""
import os

from app.db import SessionLocal
from app.menu import fill_sections, load_template
from app.models import Section, Store, User

def _p(amount, label=""):
    return [{"label": label, "amount": amount}]


# key → (label on the front page, shop name, template for the look, menu).
# The menus are kept short on purpose: the front page shows each one three
# times (phone, in-store menu, website), so there's just enough to try
# featured, sold out and coming soon. New shops get the full templates.
SAMPLES = {
    "ice_cream": ("Ice cream shop", "Seaside Scoops", "ice_cream", [
        {"name": "Today's Features", "description": "Churned this morning.", "items": [
            {"name": "Peach Cobbler", "allergens": ["milk", "wheat", "gluten"], "featured": True},
            {"name": "Blackberry Lavender", "allergens": ["milk"], "featured": True},
            {"name": "Brown Butter Pecan", "allergens": ["milk", "tree_nuts"]},
            {"name": "Maple Bacon", "allergens": ["milk"], "status": "coming_soon"}]},
        {"name": "Flavors", "items": [
            {"name": "Vanilla Bean", "allergens": ["milk", "eggs"]},
            {"name": "Dark Chocolate", "allergens": ["milk", "soy"]},
            {"name": "Mint Chip", "allergens": ["milk", "soy", "yellow_5_6", "blue_1"]},
            {"name": "Cookie Dough", "allergens": ["milk", "eggs", "wheat"], "status": "sold_out"},
            # Dairy free, so "I need to avoid: Milk" on the front page has something to show.
            {"name": "Raspberry Sorbet", "tags": ["Dairy free"]}]},
        {"name": "Cups & Cones", "items": [
            {"name": "Single", "prices": _p(5.75)},
            {"name": "Double", "prices": _p(7.5)},
            {"name": "Triple", "prices": _p(9.25)}]},
    ]),
    "cafe": ("Café", "Lantern Coffee House", "coffee", [
        {"name": "Today's Specials", "items": [
            {"name": "Pumpkin Spice Latte", "prices": _p(5.75), "allergens": ["milk"], "featured": True},
            {"name": "Honey Lavender Cold Brew", "prices": _p(5.5), "featured": True},
            {"name": "Maple Oat Latte", "prices": _p(5.5), "status": "sold_out"},
            {"name": "Peppermint Mocha", "prices": _p(5.75), "allergens": ["milk"], "status": "coming_soon"}]},
        {"name": "Espresso Bar", "items": [
            {"name": "Cappuccino", "prices": _p(4.5), "allergens": ["milk"]},
            {"name": "Latte", "prices": _p(4.75), "allergens": ["milk"]},
            {"name": "Americano", "prices": _p(3.75)}]},
    ]),
}
ORDER = ("ice_cream", "cafe")


def sample_menu_id() -> str:
    return (os.environ.get("SAMPLE_MENU_ID") or "").strip()


def sample_ids() -> dict:
    ids = {}
    if sample_menu_id():
        ids["ice_cream"] = sample_menu_id()
    for part in (os.environ.get("SAMPLE_MENUS") or "").split(","):
        key, _, pid = part.strip().partition("=")
        if key in SAMPLES and pid.strip():
            ids[key] = pid.strip()
    return ids


def sample_list() -> list[dict]:
    """For the front page: which demo shops exist, in order."""
    ids = sample_ids()
    return [{"key": k, "label": SAMPLES[k][0], "menu_id": ids[k]} for k in ORDER if k in ids]


def ensure_sample_store():
    db = SessionLocal()
    try:
        for key, pid in sample_ids().items():
            _label, name, template, sections = SAMPLES[key]
            store = db.query(Store).filter(Store.public_id == pid).first()
            if store is not None:
                # Never touch a real shop: a sample has nobody who can sign in.
                if db.query(User).filter(User.store_id == store.id).first():
                    continue
                for s in db.query(Section).filter(Section.store_id == store.id).all():
                    db.delete(s)
                db.flush()
            else:
                store = Store(name=name, public_id=pid, plan_comp=True)
                db.add(store)
                db.flush()
            store.template = template
            store.theme = dict(load_template(template)["theme"])
            fill_sections(db, store, sections)
            db.commit()
    finally:
        db.close()
