"""Keeping a store's menu in step with its Square item library.

One way, Square → Menu Control. Square lets apps read an item's sold-out mark but
not set it (ItemVariationLocationOverrides.sold_out is read-only), so
Menu Control follows Square and never writes to it.

  connect     the owner signs in to Square (OAuth code flow); tokens are
              stored encrypted with SQUARE_TOKEN_KEY
  location    the owner picks which Square location this menu follows
  full sync   every item and category; done once on connecting
  update      only what changed since Square's last `latest_time`; run on
              Square's catalog.version.updated notification and, because
              those don't always arrive, every few minutes as well

What Square owns on a linked item: its name, description, prices (one per
variation that's at this location), its sold-out mark, and the allergens
its food and beverage ingredients list (`square_allergens`, shown beside the
owner's own ticks). Everything else (tags, the owner's allergens, featured,
hidden, order, which section it sits in after the first import) stays
Menu Control's.

Configured by SQUARE_APPLICATION_ID, SQUARE_APPLICATION_SECRET,
SQUARE_TOKEN_KEY and SQUARE_ENV ("sandbox" or "production"); webhooks also
need SQUARE_WEBHOOK_SIGNATURE_KEY.
"""
import base64
import hashlib
import hmac
import json
import logging
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.orm import Session

from app.menu import ALLERGENS
from app.models import Item, Section, SquareConnection, Upload

log = logging.getLogger("menucontrol.square")

SCOPES = ("ITEMS_READ", "MERCHANT_PROFILE_READ")
REFRESH_AFTER = timedelta(days=6)        # Square: renew at least every 7 days
POLL_SECONDS = 180


class SquareError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


# ── Configuration ────────────────────────────────────────────────────────

def env() -> str:
    return "production" if os.environ.get("SQUARE_ENV") == "production" else "sandbox"


def base_url() -> str:
    return "https://connect.squareup.com" if env() == "production" else "https://connect.squareupsandbox.com"


def api_version() -> str:
    return os.environ.get("SQUARE_VERSION", "2024-10-17")


def configured() -> bool:
    return all(os.environ.get(k) for k in ("SQUARE_APPLICATION_ID", "SQUARE_APPLICATION_SECRET", "SQUARE_TOKEN_KEY"))


def _fernet() -> Fernet:
    return Fernet(os.environ["SQUARE_TOKEN_KEY"].encode())


def seal(token: str) -> str:
    return _fernet().encrypt(token.encode()).decode()


def unseal(sealed: str) -> str:
    try:
        return _fernet().decrypt(sealed.encode()).decode()
    except InvalidToken:
        raise SquareError("The stored Square sign-in can't be read. Connect Square again.")


# ── HTTP ─────────────────────────────────────────────────────────────────

def _http(method: str, url: str, headers: dict, body: bytes | None) -> tuple[int, bytes]:
    """The one place that talks to Square. Tests replace this."""
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            return res.status, res.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def _call(method: str, path: str, *, token: str | None = None, body: dict | None = None, client_auth: bool = False) -> dict:
    headers = {"Content-Type": "application/json", "Accept": "application/json", "Square-Version": api_version(),
               "User-Agent": "menucontrol-square"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if client_auth:
        headers["Authorization"] = f"Client {os.environ['SQUARE_APPLICATION_SECRET']}"
    try:
        status, raw = _http(method, base_url() + path, headers, json.dumps(body).encode() if body is not None else None)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise SquareError(f"Couldn't reach Square ({e.__class__.__name__}).")
    try:
        data = json.loads(raw or b"{}")
    except ValueError:
        data = {}
    if status >= 400:
        detail = (data.get("errors") or [{}])[0].get("detail") or data.get("message") or f"HTTP {status}"
        raise SquareError(f"Square said: {detail}", status)
    return data


# ── Signing in ───────────────────────────────────────────────────────────

def authorize_url(state: str) -> str:
    q = urllib.parse.urlencode({"client_id": os.environ["SQUARE_APPLICATION_ID"], "scope": " ".join(SCOPES),
                                "session": "false", "state": state})
    return f"{base_url()}/oauth2/authorize?{q}"


def exchange_code(code: str) -> dict:
    return _call("POST", "/oauth2/token", body={
        "client_id": os.environ["SQUARE_APPLICATION_ID"], "client_secret": os.environ["SQUARE_APPLICATION_SECRET"],
        "code": code, "grant_type": "authorization_code"})


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def save_tokens(conn: SquareConnection, data: dict):
    conn.access_token = seal(data["access_token"])
    if data.get("refresh_token"):
        conn.refresh_token = seal(data["refresh_token"])
    conn.token_expires_at = _parse_time(data.get("expires_at"))
    conn.token_refreshed_at = datetime.utcnow()
    conn.needs_reconnect = False


def access_token(db: Session, conn: SquareConnection) -> str:
    """A working access token, renewed first if it's due."""
    due = conn.token_refreshed_at is None or datetime.utcnow() - conn.token_refreshed_at > REFRESH_AFTER \
        or (conn.token_expires_at and conn.token_expires_at - datetime.utcnow() < timedelta(days=3))
    if due:
        try:
            data = _call("POST", "/oauth2/token", body={
                "client_id": os.environ["SQUARE_APPLICATION_ID"], "client_secret": os.environ["SQUARE_APPLICATION_SECRET"],
                "refresh_token": unseal(conn.refresh_token), "grant_type": "refresh_token"})
        except SquareError as e:
            if e.status in (400, 401):
                conn.needs_reconnect = True
                db.commit()
            raise
        save_tokens(conn, data)
        db.commit()
    return unseal(conn.access_token)


def revoke(conn: SquareConnection):
    """Best effort: tell Square to forget Menu Control's access."""
    try:
        _call("POST", "/oauth2/revoke", client_auth=True,
              body={"client_id": os.environ["SQUARE_APPLICATION_ID"], "merchant_id": conn.merchant_id})
    except SquareError as e:
        log.warning("Square revoke failed: %s", e)


def merchant_name(token: str, merchant_id: str) -> str | None:
    try:
        return _call("GET", f"/v2/merchants/{merchant_id}", token=token).get("merchant", {}).get("business_name")
    except SquareError:
        return None


def list_locations(db: Session, conn: SquareConnection) -> list[dict]:
    data = _call("GET", "/v2/locations", token=access_token(db, conn))
    return [{"id": loc["id"], "name": loc.get("name") or loc["id"],
             "address": ", ".join(filter(None, [(loc.get("address") or {}).get("address_line_1"),
                                                (loc.get("address") or {}).get("locality")])),
             "active": loc.get("status", "ACTIVE") == "ACTIVE"}
            for loc in data.get("locations", [])]


# ── Webhooks ─────────────────────────────────────────────────────────────

def webhook_signature_ok(raw_body: bytes, signature: str | None, notification_url: str) -> bool:
    """Square signs the notification URL followed by the raw body with the
    subscription's signature key (HMAC-SHA256, base64)."""
    key = os.environ.get("SQUARE_WEBHOOK_SIGNATURE_KEY")
    if not key or not signature:
        return False
    digest = hmac.new(key.encode(), notification_url.encode() + raw_body, hashlib.sha256).digest()
    return hmac.compare_digest(base64.b64encode(digest).decode(), signature)


# ── Sync ─────────────────────────────────────────────────────────────────

def _present(obj: dict, location_id: str) -> bool:
    if location_id in (obj.get("absent_at_location_ids") or []):
        return False
    if obj.get("present_at_all_locations", True):
        return True
    return location_id in (obj.get("present_at_location_ids") or [])


def _category_id(item_data: dict, kinds: dict | None = None) -> str | None:
    """The category an item's section comes from. Square's menu builder
    adds MENU_CATEGORY copies beside a shop's ordinary categories, and an
    item can sit in both; Square's advice is to keep handling the ordinary
    ones as before. So: the item's first ordinary category, then its
    reporting category, and a menu category only if it has nothing else."""
    kinds = kinds or {}
    cats = [c.get("id") for c in item_data.get("categories") or [] if c.get("id")]
    ordinary = [c for c in cats if kinds.get(c) != "MENU_CATEGORY"]
    if ordinary:
        return ordinary[0]
    if item_data.get("category_id"):
        return item_data["category_id"]
    reporting = (item_data.get("reporting_category") or {}).get("id")
    return reporting or (cats[0] if cats else None)


# Square's standard ingredients (CatalogItemFoodAndBeverageDetails, on
# FOOD_AND_BEV items) are the EU's fourteen allergens. As Menu Control keys:
#   GLUTEN       Square has one "Gluten", meaning the EU's cereals containing
#                gluten. It doesn't say whether that's wheat, so Menu Control marks
#                both: a customer avoiding wheat must not be shown it as safe.
#   MOLLUSCS     shellfish too, the cautious reading of Menu Control's "Shellfish".
#   CELERY, LUPIN, MUSTARD, SULPHITES  have no Menu Control equivalent; left out.
SQUARE_INGREDIENTS = {
    "MILK": ["milk"], "EGGS": ["eggs"], "PEANUTS": ["peanuts"], "TREE_NUTS": ["tree_nuts"],
    "GLUTEN": ["wheat", "gluten"], "SOY": ["soy"], "SESAME": ["sesame"], "FISH": ["fish"],
    "CRUSTACEANS": ["shellfish"], "MOLLUSCS": ["shellfish"],
}
# A seller's own (CUSTOM) ingredient counts when its name is one of these,
# ignoring case, spaces and punctuation: how coconut and the dyes, which
# Square's list doesn't have, get from Square to Menu Control.
_CUSTOM_INGREDIENTS = {
    "milk": ["milk"], "dairy": ["milk"], "egg": ["eggs"], "eggs": ["eggs"],
    "peanut": ["peanuts"], "peanuts": ["peanuts"], "treenut": ["tree_nuts"], "treenuts": ["tree_nuts"],
    "nuts": ["tree_nuts"], "wheat": ["wheat"], "gluten": ["wheat", "gluten"], "soy": ["soy"], "soya": ["soy"],
    "sesame": ["sesame"], "fish": ["fish"], "shellfish": ["shellfish"], "coconut": ["coconut"],
    "red40": ["red_40"], "yellow5": ["yellow_5_6"], "yellow6": ["yellow_5_6"], "yellow5and6": ["yellow_5_6"],
    "yellow56": ["yellow_5_6"], "blue1": ["blue_1"],
}


def square_allergens(item_data: dict) -> list[str]:
    """The Menu Control allergens Square lists for an item, from its food and
    beverage ingredients. Dietary preferences ("Nut free", "Vegan") are
    claims about what isn't in it, so they add nothing here."""
    found = set()
    for ing in (item_data.get("food_and_beverage_details") or {}).get("ingredients") or []:
        if ing.get("standard_name"):
            found.update(SQUARE_INGREDIENTS.get(ing["standard_name"], []))
        else:
            key = "".join(c for c in (ing.get("custom_name") or "").lower() if c.isalnum())
            found.update(_CUSTOM_INGREDIENTS.get(key, []))
    return [k for k in ALLERGENS if k in found]


def menu_fields(obj: dict, location_id: str, kinds: dict | None = None) -> dict | None:
    """What a Square item looks like on the menu at this location, or None
    if it isn't on sale there."""
    if obj.get("is_deleted") or not _present(obj, location_id):
        return None
    data = obj.get("item_data") or {}
    if data.get("is_archived"):
        return None
    sizes = []
    for v in data.get("variations") or []:
        if v.get("is_deleted") or not _present(v, location_id):
            continue
        vd = v.get("item_variation_data") or {}
        sold = any(o.get("location_id") == location_id and o.get("sold_out")
                   for o in vd.get("location_overrides") or [])
        money = vd.get("price_money") if vd.get("pricing_type", "FIXED_PRICING") == "FIXED_PRICING" else None
        sizes.append((vd.get("ordinal", 0), (vd.get("name") or "").strip(), money, sold))
    if not sizes:
        return None
    sizes.sort(key=lambda s: s[0])
    available = [s for s in sizes if not s[3]]
    shown = available or sizes                    # one size out: drop it; all out: keep them, marked sold out
    prices = []
    for _, name, money, _ in shown:
        if not money or money.get("amount") is None:
            continue
        label = "" if len(shown) == 1 and name.lower() in ("", "regular") else name[:20]
        prices.append({"label": label, "amount": round(money["amount"] / 100, 2)})
    description = (data.get("description_plaintext") or data.get("description") or "").strip() or None
    return {"name": (data.get("name") or "Untitled")[:80], "description": description[:300] if description else None,
            "prices": prices[:6], "square_sold_out": not available, "square_allergens": square_allergens(data),
            "category_id": _category_id(data, kinds)}


_locks: dict[int, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock_for(store_id: int) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(store_id, threading.Lock())


def _search(token: str, begin_time: str | None) -> tuple[list[dict], str | None]:
    objects, cursor, latest = [], None, None
    while True:
        body = {"object_types": ["ITEM", "CATEGORY"], "include_deleted_objects": True, "limit": 1000}
        if begin_time:
            body["begin_time"] = begin_time
        if cursor:
            body["cursor"] = cursor
        data = _call("POST", "/v2/catalog/search", token=token, body=body)
        objects += data.get("objects") or []
        latest = data.get("latest_time") or latest
        cursor = data.get("cursor")
        if not cursor:
            return objects, latest


def _categories(token: str, ids: list[str]) -> dict:
    """{id: (name, category_type)} for categories not in this sync's results."""
    out = {}
    for start in range(0, len(ids), 1000):
        data = _call("POST", "/v2/catalog/batch-retrieve", token=token, body={"object_ids": ids[start:start + 1000]})
        for o in data.get("objects") or []:
            cd = o.get("category_data") or {}
            out[o["id"]] = (cd.get("name"), cd.get("category_type"))
    return out


MAX_PHOTO_BYTES = 12 * 1024 * 1024


def _sync_photos(db: Session, token: str, store_id: int, items: list[dict], rows: dict):
    """Each Square item's first photo becomes the item's photo. A photo is
    fetched once (square_image_id remembers it); one that fails to download
    is left for the next sync and never stops the rest."""
    from app.media import store_image
    wanted: dict[str, list] = {}
    for obj in items:
        row = rows.get(obj["id"])
        if row is None:
            continue
        ids = (obj.get("item_data") or {}).get("image_ids") or []
        if not ids:
            if row.square_image_id:          # the photo was removed in Square
                row.square_image_id = None
                row.photo_upload_id = None
            continue
        if row.square_image_id != ids[0]:
            wanted.setdefault(ids[0], []).append(row)
    if not wanted:
        return
    data = _call("POST", "/v2/catalog/batch-retrieve", token=token, body={"object_ids": list(wanted)[:100]})
    for obj in data.get("objects") or []:
        url = (obj.get("image_data") or {}).get("url") or ""
        if obj.get("type") != "IMAGE" or not url.startswith("https://") or obj["id"] not in wanted:
            continue
        try:
            status, raw = _http("GET", url, {"User-Agent": "MenuControl"}, None)
            if status != 200 or len(raw) > MAX_PHOTO_BYTES:
                continue
            filename, w, h, n = store_image(raw)
        except Exception:
            log.warning("Square photo %s couldn't be fetched", obj["id"])
            continue
        up = Upload(store_id=store_id, filename=filename, width=w, height=h, bytes=n)
        db.add(up)
        db.flush()
        for row in wanted[obj["id"]]:
            row.photo_upload_id = up.id
            row.square_image_id = obj["id"]


def sync(db: Session, conn: SquareConnection, full: bool = False) -> dict:
    """Bring the store's Square items up to date. Returns counts."""
    with _lock_for(conn.store_id):
        if not conn.location_id:
            raise SquareError("Pick which Square location this menu follows first.")
        try:
            token = access_token(db, conn)
            objects, latest = _search(token, None if full or not conn.sync_cursor else conn.sync_cursor)
        except SquareError as e:
            if e.status == 401:
                conn.needs_reconnect = True
            conn.last_error = str(e)
            db.commit()
            raise
        counts = {"added": 0, "updated": 0, "removed": 0}
        loc = conn.location_id
        sid = conn.store_id

        sections = {s.square_category_id: s for s in db.query(Section).filter(
            Section.store_id == sid, Section.square_category_id.isnot(None))}
        cats = {o["id"]: o.get("category_data") or {}
                for o in objects if o.get("type") == "CATEGORY" and not o.get("is_deleted")}
        names = {cid: cd.get("name") for cid, cd in cats.items()}
        kinds = {cid: cd.get("category_type") for cid, cd in cats.items()}
        for cid, name in names.items():
            if cid in sections and name and sections[cid].name != name[:60]:
                sections[cid].name = name[:60]

        items = [o for o in objects if o.get("type") == "ITEM"]
        # The type of every category the changed items name, so menu
        # categories can be told from ordinary ones (_category_id).
        named = {c.get("id") for o in items for c in (o.get("item_data") or {}).get("categories") or [] if c.get("id")}
        unknown = sorted(c for c in named if c not in kinds)
        for cid, (name, kind) in _categories(token, unknown).items():
            names.setdefault(cid, name)
            kinds[cid] = kind
        shaped = {o["id"]: menu_fields(o, loc, kinds) for o in items}
        wanted = {f["category_id"] for f in shaped.values() if f and f["category_id"]}
        missing = [c for c in wanted if c not in sections and c not in names]
        names.update({cid: name for cid, (name, _kind) in _categories(token, missing).items()})

        def section_for(cid):
            key = cid or "uncategorized"
            if key not in sections:
                last = db.query(Section).filter(Section.store_id == sid).order_by(Section.position.desc()).first()
                s = Section(store_id=sid, name=((names.get(cid) if cid else None) or "Menu")[:60],
                            square_category_id=key, position=(last.position + 1) if last else 0)
                db.add(s)
                db.flush()
                sections[key] = s
            return sections[key]

        linked = {i.square_item_id: i for i in db.query(Item).filter(
            Item.store_id == sid, Item.square_item_id.in_([o["id"] for o in items]))} if items else {}
        rows = {}
        for obj in items:
            fields = shaped[obj["id"]]
            existing = linked.get(obj["id"])
            if fields is None:
                if existing:
                    db.delete(existing)
                    counts["removed"] += 1
                continue
            cid = fields.pop("category_id")
            if existing is None:
                section = section_for(cid)
                last = db.query(Item).filter(Item.section_id == section.id).order_by(Item.position.desc()).first()
                row = Item(store_id=sid, section_id=section.id, square_item_id=obj["id"],
                           position=(last.position + 1) if last else 0, **fields)
                db.add(row)
                rows[obj["id"]] = row
                counts["added"] += 1
            else:
                changed = False
                for k, v in fields.items():
                    if getattr(existing, k) != v:
                        setattr(existing, k, v)
                        changed = True
                counts["updated"] += changed
                rows[obj["id"]] = existing
        db.flush()
        _sync_photos(db, token, sid, items, rows)
        conn.sync_cursor = latest or conn.sync_cursor
        conn.last_synced_at = datetime.utcnow()
        conn.last_error = None
        db.commit()
        return counts


def start_poller(session_factory):
    """Every few minutes, update every connected store. A plain thread:
    the calls to Square block, and on the event loop they'd stall every
    screen's request while they ran."""
    def loop():
        while True:
            time.sleep(POLL_SECONDS)
            db = session_factory()
            try:
                for conn in db.query(SquareConnection).filter(SquareConnection.location_id.isnot(None),
                                                               SquareConnection.needs_reconnect.is_(False)).all():
                    try:
                        sync(db, conn)
                    except Exception:
                        db.rollback()
                        log.exception("Square sync failed for store %s", conn.store_id)
            finally:
                db.close()
    threading.Thread(target=loop, name="square-poller", daemon=True).start()
