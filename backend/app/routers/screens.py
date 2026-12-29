"""The owner's side of TVs: pair one by its code, change what it shows,
add slides, upload pictures. Rows are reached only through `owned()`."""
import re
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import RateLimiter, current_store, owned
from app.db import get_db
from app.media import MAX_STORE_BYTES, MAX_UPLOAD_BYTES, MAX_VIDEO_BYTES, remove_file, store_image, store_video
from app.models import Item, PairingRequest, Section, Screen, Slide, Store, Upload, new_screen_token
from app import billing, playback
from app.routers.tv import normalize_code

router = APIRouter(prefix="/api", tags=["screens"])

MAX_SCREENS = 20
MAX_SLIDES = 30
ONLINE_WITHIN = timedelta(minutes=2)

# Six characters from 26 is about 300 million codes, live for 15 minutes;
# ten guesses per store per 15 minutes makes guessing someone else's
# waiting TV hopeless.
claim_limiter = RateLimiter(limit=10, window=15 * 60)

_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def screen_out(s: Screen) -> dict:
    online = bool(s.last_seen_at and datetime.utcnow() - s.last_seen_at < ONLINE_WITHIN)
    testing = bool(s.test_until and s.test_until > datetime.utcnow())
    return {"id": s.id, **playback.screen_settings(s), "display": s.display, "reported": s.reported,
            "alerts": bool(s.alerts), "offline_since": s.offline_since.isoformat() + "Z" if s.offline_since else None,
            "location_id": s.location_id,
            "testing_until": s.test_until.isoformat() + "Z" if testing else None,
            "token": s.token, "online": online,
            "last_seen_at": s.last_seen_at.isoformat() + "Z" if s.last_seen_at else None}


def slide_admin_out(sl: Slide) -> dict:
    return {**playback.slide_out(sl), "upload_id": sl.upload_id, "position": sl.position,
            "is_active": sl.is_active, "start_date": sl.start_date, "end_date": sl.end_date,
            "days": sl.days, "start_time": sl.start_time, "end_time": sl.end_time}


class Claim(BaseModel):
    code: str = Field(min_length=4, max_length=20)
    name: str = Field(min_length=1, max_length=60)


class ScreenFields(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=60)
    orientation: Optional[str] = None
    rotate: Optional[int] = None
    layout: Optional[str] = None
    columns: Optional[int] = Field(None, ge=0, le=4)
    section_ids: Optional[list[int]] = Field(None, max_length=100)
    show_all_sections: Optional[bool] = None
    show_descriptions: Optional[bool] = None
    show_header: Optional[bool] = None
    page_seconds: Optional[int] = Field(None, ge=5, le=300)
    show_qr: Optional[bool] = None
    alerts: Optional[bool] = None
    show_photos: Optional[bool] = None
    language: Optional[str] = None
    location_id: Optional[int] = None

    @field_validator("language")
    @classmethod
    def _lang(cls, v):
        if v is not None and v not in ("primary", "alt", "both"):
            raise ValueError("Choose primary, alt or both.")
        return v

    @field_validator("orientation")
    @classmethod
    def _o(cls, v):
        if v is not None and v not in playback.ORIENTATIONS:
            raise ValueError("Choose auto, portrait or landscape.")
        return v

    @field_validator("rotate")
    @classmethod
    def _r(cls, v):
        if v is not None and v not in playback.ROTATIONS:
            raise ValueError("Rotate by 0, 90, 180 or 270 degrees.")
        return v

    @field_validator("layout")
    @classmethod
    def _l(cls, v):
        if v is not None and v not in playback.LAYOUTS:
            raise ValueError("Unknown layout.")
        return v


DISPLAY_KINDS = ("tv", "monitor", "projector")
CONNECTIONS = ("built_in", "stick", "computer")
_ASPECT_MIN, _ASPECT_MAX = 1.0, 4.0     # square up to 32:9 super-ultrawide


class DisplayIn(BaseModel):
    """A display, as the owner described it in the dashboard. The dashboard
    works out the drawing choices (`aspect`, `text_scale`, `safe_margin`,
    `high_contrast`) from the rest and sends both, so a later change to the
    model list never changes how an existing screen draws."""
    kind: str
    connection: Optional[str] = None
    catalog_id: Optional[str] = Field(None, max_length=60)
    brand: Optional[str] = Field(None, max_length=60)
    model: Optional[str] = Field(None, max_length=80)
    platform: Optional[str] = Field(None, max_length=40)
    stick: Optional[str] = Field(None, max_length=40)
    mount: str = "landscape"
    shape: Optional[str] = Field(None, max_length=10)
    unit: str = "in"
    diagonal_in: Optional[float] = Field(None, gt=5, le=400)
    width_in: Optional[float] = Field(None, gt=3, le=400)
    height_in: Optional[float] = Field(None, gt=3, le=400)
    res_width: Optional[int] = Field(None, ge=320, le=16000)
    res_height: Optional[int] = Field(None, ge=200, le=16000)
    viewing_ft: float = Field(8, ge=1, le=150)
    # What the TV draws with:
    aspect: float                                  # width ÷ height of the picture, as mounted
    text_scale: float = Field(1.0, ge=0.6, le=2.0)
    safe_margin: float = Field(0, ge=0, le=0.1)    # share of each edge left clear for overscan
    high_contrast: bool = False

    @field_validator("kind")
    @classmethod
    def _kind(cls, v):
        if v not in DISPLAY_KINDS:
            raise ValueError("A display is a TV, a monitor or a projector.")
        return v

    @field_validator("mount")
    @classmethod
    def _mount(cls, v):
        if v not in ("landscape", "portrait"):
            raise ValueError("Mounted wide or tall.")
        return v

    @field_validator("unit")
    @classmethod
    def _unit(cls, v):
        if v not in ("in", "cm"):
            raise ValueError("Inches or centimetres.")
        return v

    @field_validator("connection")
    @classmethod
    def _conn(cls, v):
        if v is not None and v not in CONNECTIONS:
            raise ValueError("Unknown connection.")
        return v

    @field_validator("aspect")
    @classmethod
    def _aspect(cls, v):
        # Stored as mounted: a portrait TV is below 1. Check the shape, not
        # the direction.
        wide = v if v >= 1 else 1 / v if v > 0 else 0
        if not (_ASPECT_MIN <= wide <= _ASPECT_MAX):
            raise ValueError("That picture shape isn't one a display can have.")
        return round(v, 4)


SLIDE_STYLES = ("headline", "price", "photo_caption", "split")


class SlideFields(BaseModel):
    kind: Optional[str] = None
    style: Optional[str] = None
    title: Optional[str] = Field(None, max_length=80)
    body: Optional[str] = Field(None, max_length=400)
    upload_id: Optional[int] = None
    seconds: Optional[int] = Field(None, ge=3, le=300)
    is_active: Optional[bool] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    days: Optional[list[int]] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None

    @field_validator("kind")
    @classmethod
    def _k(cls, v):
        if v is not None and v not in ("announcement", "image", "video"):
            raise ValueError("A slide is an announcement, an image or a video.")
        return v

    @field_validator("style")
    @classmethod
    def _style(cls, v):
        if v is not None and v not in SLIDE_STYLES:
            raise ValueError("Unknown slide style.")
        return v

    @field_validator("start_date", "end_date")
    @classmethod
    def _d(cls, v):
        if v in (None, ""):
            return None
        try:
            if not _DATE.match(v):
                raise ValueError
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            raise ValueError("Dates look like 2026-12-24.")
        return v

    @field_validator("start_time", "end_time")
    @classmethod
    def _t(cls, v):
        if v in (None, ""):
            return None
        if not _TIME.match(v):
            raise ValueError("Times look like 14:30.")
        return v

    @field_validator("days")
    @classmethod
    def _days(cls, v):
        if v is None:
            return None
        if any(d not in range(7) for d in v):
            raise ValueError("Days are 0 (Monday) to 6 (Sunday).")
        days = sorted(set(v))
        return days or None

    @field_validator("title", "body")
    @classmethod
    def _strip(cls, v):
        return (v.strip() or None) if v is not None else None


class NewSlide(SlideFields):
    kind: str = "announcement"


class Order(BaseModel):
    ids: list[int] = Field(max_length=200)


# ── Screens ──────────────────────────────────────────────────────────────

@router.get("/screens")
def list_screens(store: Store = Depends(current_store), db: Session = Depends(get_db)):
    rows = db.query(Screen).filter(Screen.store_id == store.id).order_by(Screen.id).all()
    return [screen_out(s) for s in rows]


@router.post("/screens/pair")
def pair_screen(data: Claim, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    if not claim_limiter.hit(f"store:{store.id}"):
        raise HTTPException(429, "Too many codes tried. Wait a few minutes.")
    code = normalize_code(data.code)
    req = db.query(PairingRequest).filter(PairingRequest.code == code).first()
    if req is None or req.screen_id is not None or req.expires_at < datetime.utcnow():
        raise HTTPException(404, "That code isn't showing on any screen. Check it, or reload that screen's page for a new one.")
    if db.query(Screen).filter(Screen.store_id == store.id).count() >= MAX_SCREENS:
        raise HTTPException(400, f"Up to {MAX_SCREENS} screens per shop.")
    if not billing.free_screens_left(db, store):
        billing.require_pro(db, store, f"A screen beyond the first {billing.FREE_SCREENS}")
    screen = Screen(store_id=store.id, name=data.name.strip() or "Screen")
    db.add(screen)
    db.flush()
    req.screen_id = screen.id
    db.commit()
    return screen_out(screen)


@router.patch("/screens/{screen_id}")
def update_screen(screen_id: int, data: ScreenFields, store: Store = Depends(current_store),
                  db: Session = Depends(get_db)):
    s = owned(db, Screen, screen_id, store)
    fields = data.model_dump(exclude_unset=True)
    if fields.pop("show_all_sections", None):
        s.section_ids = None
    if fields.get("section_ids") is not None:
        mine = {sid for (sid,) in db.query(Section.id).filter(Section.store_id == store.id)}
        if not set(fields["section_ids"]) <= mine:
            raise HTTPException(404, "Not found.")
        s.section_ids = list(dict.fromkeys(fields.pop("section_ids")))
    fields.pop("section_ids", None)
    if "location_id" in fields:
        from app.locations import location_of
        loc = location_of(db, store, fields.pop("location_id"))
        s.location_id = None if loc.is_primary else loc.id
    for k, v in fields.items():
        if v is not None:
            setattr(s, k, v.strip() if k == "name" else v)
    db.commit()
    return screen_out(s)


@router.delete("/screens/{screen_id}")
def delete_screen(screen_id: int, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    s = owned(db, Screen, screen_id, store)
    db.delete(s)
    db.commit()
    return {"ok": True}


@router.put("/screens/{screen_id}/display")
def set_display(screen_id: int, data: DisplayIn, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    s = owned(db, Screen, screen_id, store)
    s.display = data.model_dump()
    # The mounting decides portrait or landscape from here on.
    s.orientation = "portrait" if data.aspect < 1 else "landscape"
    db.commit()
    return screen_out(s)


@router.delete("/screens/{screen_id}/display")
def clear_display(screen_id: int, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    s = owned(db, Screen, screen_id, store)
    s.display = None
    s.orientation = "auto"
    db.commit()
    return screen_out(s)


TEST_MINUTES = 3


@router.post("/screens/{screen_id}/test")
def start_test(screen_id: int, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    """Shows the edge-and-shape test card on the TV for a few minutes (or
    until stopped), so the owner can see from the TV itself whether the
    edges are cut off and the shape is right."""
    s = owned(db, Screen, screen_id, store)
    s.test_until = datetime.utcnow() + timedelta(minutes=TEST_MINUTES)
    db.commit()
    return screen_out(s)


@router.delete("/screens/{screen_id}/test")
def stop_test(screen_id: int, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    s = owned(db, Screen, screen_id, store)
    s.test_until = None
    db.commit()
    return screen_out(s)


@router.post("/screens/{screen_id}/new-link")
def new_link(screen_id: int, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    """A fresh token: the TV currently using the old one goes back to its
    pairing code. For a TV that was lost, sold, or set up by someone who
    has left."""
    s = owned(db, Screen, screen_id, store)
    s.token = new_screen_token()
    db.commit()
    return screen_out(s)


@router.get("/screens/{screen_id}/preview")
def preview(screen_id: int, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    """Exactly what the TV is being sent, for the dashboard's live preview."""
    return playback.build(db, owned(db, Screen, screen_id, store))


# ── Slides ───────────────────────────────────────────────────────────────

@router.get("/screens/{screen_id}/slides")
def list_slides(screen_id: int, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    s = owned(db, Screen, screen_id, store)
    return [slide_admin_out(sl) for sl in s.slides]


def _check_upload(db, store, upload_id):
    if upload_id is not None:
        owned(db, Upload, upload_id, store)


@router.post("/screens/{screen_id}/slides")
def create_slide(screen_id: int, data: NewSlide, store: Store = Depends(current_store),
                 db: Session = Depends(get_db)):
    s = owned(db, Screen, screen_id, store)
    if len(s.slides) >= MAX_SLIDES:
        raise HTTPException(400, f"Up to {MAX_SLIDES} slides per screen.")
    _check_upload(db, store, data.upload_id)
    sl = Slide(store_id=store.id, screen_id=s.id, position=len(s.slides), kind=data.kind)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(sl, k, v)
    if _pro_slide(sl):
        billing.require_pro(db, store, _pro_slide(sl))
    db.add(sl)
    db.flush()
    db.refresh(sl)
    _require_content(sl)
    db.commit()
    return slide_admin_out(sl)


def _pro_slide(sl: Slide) -> str | None:
    """What makes a slide a Pro one, as words for the message, or None."""
    if sl.kind == "video":
        return "A video slide"
    if sl.kind == "announcement" and (sl.style or "headline") != "headline":
        return "That slide style"
    return None


def _require_content(sl: Slide):
    kind_of_upload = sl.upload.kind if sl.upload else None
    if sl.kind == "image" and kind_of_upload != "image":
        raise HTTPException(422, "Choose a picture for an image slide.")
    if sl.kind == "video" and kind_of_upload != "video":
        raise HTTPException(422, "Choose a video for a video slide.")
    if sl.kind == "announcement":
        if not (sl.title or sl.body):
            raise HTTPException(422, "Give the announcement a title or some text.")
        if (sl.style or "headline") in ("photo_caption", "split") and kind_of_upload != "image":
            raise HTTPException(422, "Choose a photo for this style.")


@router.patch("/slides/{slide_id}")
def update_slide(slide_id: int, data: SlideFields, store: Store = Depends(current_store),
                 db: Session = Depends(get_db)):
    sl = owned(db, Slide, slide_id, store)
    fields = data.model_dump(exclude_unset=True)
    if "upload_id" in fields:
        _check_upload(db, store, fields["upload_id"])
    for k, v in fields.items():
        if v is None and k in ("kind", "seconds", "is_active"):
            continue
        setattr(sl, k, v)
    # A Pro slide left from Pro keeps playing; changing it needs Pro, but
    # switching it off doesn't.
    if _pro_slide(sl) and fields.get("is_active") is not False and db.is_modified(sl):
        billing.require_pro(db, store, _pro_slide(sl))
    db.flush()
    db.refresh(sl)
    _require_content(sl)
    db.commit()
    return slide_admin_out(sl)


@router.delete("/slides/{slide_id}")
def delete_slide(slide_id: int, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    sl = owned(db, Slide, slide_id, store)
    db.delete(sl)
    db.commit()
    return {"ok": True}


@router.post("/screens/{screen_id}/slides/order")
def order_slides(screen_id: int, data: Order, store: Store = Depends(current_store),
                 db: Session = Depends(get_db)):
    s = owned(db, Screen, screen_id, store)
    by_id = {sl.id: sl for sl in s.slides}
    if sorted(data.ids) != sorted(by_id):
        raise HTTPException(400, "The order must list each slide exactly once.")
    for pos, sid in enumerate(data.ids):
        by_id[sid].position = pos
    db.commit()
    return [slide_admin_out(by_id[i]) for i in data.ids]


# ── Uploads ──────────────────────────────────────────────────────────────

# A plain `def`, so FastAPI runs it in a worker thread: decoding and
# re-encoding a large photo would otherwise hold up every TV's poll.
@router.post("/uploads")
def upload(file: UploadFile = File(...), store: Store = Depends(current_store),
           db: Session = Depends(get_db)):
    raw = file.file.read(MAX_UPLOAD_BYTES + 1)
    _room_for(db, store, len(raw))
    filename, w, h, n = store_image(raw)
    up = Upload(store_id=store.id, filename=filename, width=w, height=h, bytes=n)
    db.add(up)
    db.commit()
    return {"id": up.id, "url": f"/media/{filename}", "width": w, "height": h, "kind": "image"}


@router.post("/uploads/video")
def upload_video(file: UploadFile = File(...), width: int = 0, height: int = 0,
                 store: Store = Depends(current_store), db: Session = Depends(get_db)):
    """An MP4 for a video slide. The dashboard reads its size from the file
    before sending; it only labels the upload."""
    billing.require_pro(db, store, "Video")
    raw = file.file.read(MAX_VIDEO_BYTES + 1)
    _room_for(db, store, len(raw))
    filename, n = store_video(raw)
    up = Upload(store_id=store.id, filename=filename, width=max(0, min(width, 16000)),
                height=max(0, min(height, 16000)), bytes=n, kind="video")
    db.add(up)
    db.commit()
    return {"id": up.id, "url": f"/media/{filename}", "width": up.width, "height": up.height, "kind": "video"}


def _room_for(db, store, adding: int):
    used = db.query(func.coalesce(func.sum(Upload.bytes), 0)).filter(Upload.store_id == store.id).scalar()
    if used + adding > MAX_STORE_BYTES:
        raise HTTPException(400, "Your pictures and videos are using all their space (500 MB). Remove some first.")


@router.delete("/uploads/{upload_id}")
def delete_upload(upload_id: int, store: Store = Depends(current_store), db: Session = Depends(get_db)):
    up = owned(db, Upload, upload_id, store)
    if db.query(Slide).filter(Slide.upload_id == up.id).count():
        raise HTTPException(400, "A slide still uses this picture.")
    if db.query(Item).filter(Item.photo_upload_id == up.id).count():
        raise HTTPException(400, "A menu item still uses this photo.")
    if store.logo_upload_id == up.id:
        raise HTTPException(400, "This picture is your logo. Remove it from Brand & appearance first.")
    filename = up.filename
    db.delete(up)
    db.commit()
    remove_file(filename)
    return {"ok": True}
