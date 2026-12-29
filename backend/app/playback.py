"""What a TV shows right now: its settings, the store's public menu (cut to
the sections the screen is set to show), and the slides on the air.

The ETag is a hash of the whole payload rather than the store version,
because a slide's schedule can switch it on or off with nothing written.
Polling every few seconds is still cheap: building the payload is a few
small queries, and an unchanged one goes back as an empty 304.
"""
import hashlib
import json
import os
from datetime import datetime

from sqlalchemy.orm import Session

from app import oneshop
from app.menu import public_menu
from app.models import Screen, Slide, Store
from app.schedule import local_now, on_air

LAYOUTS = ("columns", "featured")
ORIENTATIONS = ("auto", "portrait", "landscape")
ROTATIONS = (0, 90, 180, 270)


def screen_settings(s: Screen) -> dict:
    return {"name": s.name, "orientation": s.orientation, "rotate": s.rotate, "layout": s.layout,
            "columns": s.columns, "section_ids": s.section_ids, "show_descriptions": s.show_descriptions,
            "show_header": s.show_header, "page_seconds": s.page_seconds, "display": render_profile(s.display),
            "show_qr": bool(s.show_qr), "show_photos": bool(s.show_photos), "language": s.language or "primary"}


def render_profile(display: dict | None) -> dict | None:
    """The part of the display setup the TV draws with. The rest (make,
    model, how it's connected) is for the dashboard only."""
    if not display:
        return None
    return {k: display.get(k) for k in ("aspect", "text_scale", "safe_margin", "high_contrast")}


def slide_out(sl: Slide) -> dict:
    media = f"/media/{sl.upload.filename}" if sl.upload else None
    return {"id": sl.id, "kind": sl.kind, "style": sl.style or "headline", "title": sl.title, "body": sl.body,
            "seconds": sl.seconds, "image": media if sl.upload and sl.upload.kind == "image" else None,
            "video": media if sl.upload and sl.upload.kind == "video" else None}


def build(db: Session, screen: Screen) -> dict:
    store = db.get(Store, screen.store_id)
    from app.locations import location_of
    location = location_of(db, store, screen.location_id)
    menu = public_menu(db, store, location)
    if screen.section_ids is not None:
        wanted = set(screen.section_ids)
        menu["sections"] = [s for s in menu["sections"] if s["id"] in wanted]
    now = local_now(store.timezone)
    slides = [slide_out(sl) for sl in db.query(Slide).filter(Slide.screen_id == screen.id)
              .order_by(Slide.position, Slide.id).all()
              if on_air(sl, now) and (sl.kind not in ("image", "video") or sl.upload)]
    test = bool(screen.test_until and screen.test_until > datetime.utcnow())
    out = {"screen": screen_settings(screen), "menu": menu, "slides": slides, "test_pattern": test}
    base = site_url()
    if screen.show_qr and base:
        # Where the corner QR code goes: the shop's own menu page.
        out["qr_url"] = f"{base}/m/{store.public_id}"
    return out


def site_url() -> str:
    """The address a customer's phone reaches the menu page at, or "" when
    there isn't one: no PUBLIC_URL is set, or this is one shop on its own
    device (app/oneshop.py), whose menu can't be reached from outside the
    shop. With no address a screen shows no QR code, rather than one that
    leads nowhere."""
    if oneshop.on():
        return ""
    return (os.environ.get("PUBLIC_URL") or "").rstrip("/")


def etag(payload: dict) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return '"' + hashlib.sha256(raw).hexdigest()[:32] + '"'
