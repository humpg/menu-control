"""The Square connection, against a fake Square.

Only the network call (`square._http`) is replaced: the fake answers the
same endpoints Square does, and everything above it (sign-in, token
storage, the sync, the routes) runs for real.
"""
import base64
import hashlib
import hmac
import json
from urllib.parse import parse_qs, urlparse

import pytest
from cryptography.fernet import Fernet

from conftest import auth, sign_up


def var(vid, name, cents, *, sold_out_at=None, ordinal=0, present_at=None):
    v = {"id": vid, "type": "ITEM_VARIATION", "present_at_all_locations": present_at is None,
         "item_variation_data": {"name": name, "ordinal": ordinal, "pricing_type": "FIXED_PRICING",
                                 "price_money": {"amount": cents, "currency": "USD"}}}
    if present_at is not None:
        v["present_at_location_ids"] = present_at
    if sold_out_at:
        v["item_variation_data"]["location_overrides"] = [{"location_id": sold_out_at, "sold_out": True}]
    return v


def item(iid, name, variations, *, category=None, t=1, present_at=None, archived=False, description=None):
    o = {"id": iid, "type": "ITEM", "updated_at": t, "present_at_all_locations": present_at is None,
         "item_data": {"name": name, "variations": variations}}
    if present_at is not None:
        o["present_at_location_ids"] = present_at
    if category:
        o["item_data"]["categories"] = [{"id": category}]
    if archived:
        o["item_data"]["is_archived"] = True
    if description:
        o["item_data"]["description_plaintext"] = description
    return o


def category(cid, name, t=1):
    return {"id": cid, "type": "CATEGORY", "updated_at": t, "category_data": {"name": name}}


class FakeSquare:
    PAGE = 3

    def __init__(self):
        self.objects = {}
        self.clock = 1
        self.valid_tokens = set()
        self.refreshes = 0
        self.revoked = []
        self.searches = []

    def put(self, *objs):
        for o in objs:
            self.clock += 1
            o["updated_at"] = self.clock
            self.objects[o["id"]] = o

    def delete(self, oid):
        self.clock += 1
        self.objects[oid] = {"id": oid, "type": self.objects[oid]["type"], "is_deleted": True, "updated_at": self.clock}

    def __call__(self, method, url, headers, body):
        path = urlparse(url).path
        data = json.loads(body) if body else {}
        bearer = headers.get("Authorization", "")
        if path == "/oauth2/token":
            if data.get("grant_type") == "authorization_code":
                if data.get("code") != "good-code" or data.get("client_secret") != "app-secret":
                    return 401, json.dumps({"errors": [{"detail": "bad code"}]}).encode()
                tok = "acc-1"
            else:
                if data.get("refresh_token") != "ref-1":
                    return 401, json.dumps({"errors": [{"detail": "revoked"}]}).encode()
                self.refreshes += 1
                tok = f"acc-r{self.refreshes}"
            self.valid_tokens.add(tok)
            return 200, json.dumps({"access_token": tok, "refresh_token": "ref-1", "merchant_id": "MERCH1",
                                    "expires_at": "2099-01-01T00:00:00Z"}).encode()
        if path == "/oauth2/revoke":
            self.revoked.append(data.get("merchant_id"))
            return 200, b'{"success": true}'
        if not bearer.startswith("Bearer ") or bearer[7:] not in self.valid_tokens:
            return 401, json.dumps({"errors": [{"detail": "unauthorized"}]}).encode()
        if path == "/v2/merchants/MERCH1":
            return 200, json.dumps({"merchant": {"business_name": "Shop A on Square"}}).encode()
        if path == "/v2/locations":
            return 200, json.dumps({"locations": [
                {"id": "L1", "name": "Boardwalk", "status": "ACTIVE", "address": {"address_line_1": "1 Beach Ave"}},
                {"id": "L2", "name": "Downtown", "status": "ACTIVE"}]}).encode()
        if path == "/v2/catalog/search":
            self.searches.append(data)
            begin = int(data.get("begin_time") or 0)
            objs = sorted((o for o in self.objects.values() if o["updated_at"] > begin), key=lambda o: o["updated_at"])
            start = int(data.get("cursor") or 0)
            page = objs[start:start + self.PAGE]
            out = {"objects": page, "latest_time": str(self.clock)}
            if start + self.PAGE < len(objs):
                out["cursor"] = str(start + self.PAGE)
            return 200, json.dumps(out).encode()
        if path == "/v2/catalog/batch-retrieve":
            return 200, json.dumps({"objects": [self.objects[i] for i in data["object_ids"] if i in self.objects]}).encode()
        return 404, b"{}"


@pytest.fixture
def fake(monkeypatch):
    import app.square as sq
    f = FakeSquare()
    monkeypatch.setattr(sq, "_http", f)
    monkeypatch.setenv("SQUARE_APPLICATION_ID", "sq-app")
    monkeypatch.setenv("SQUARE_APPLICATION_SECRET", "app-secret")
    monkeypatch.setenv("SQUARE_TOKEN_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("SQUARE_WEBHOOK_SIGNATURE_KEY", "whsec")
    monkeypatch.setenv("PUBLIC_URL", "https://menucontrol.example")
    f.put(category("C1", "Cones & Cups"), category("C2", "Shakes"),
          item("I1", "Single Cone", [var("V1", "Regular", 575)], category="C1", description="One scoop."),
          item("I2", "Milkshake", [var("V2", "Regular", 725, ordinal=0), var("V3", "Large", 875, ordinal=1)], category="C2"),
          item("I3", "Sundae", [var("V4", "Regular", 895, sold_out_at="L1")], category="C2"),
          item("I4", "Downtown Only", [var("V5", "Regular", 500)], category="C1", present_at=["L2"]),
          item("I5", "Old Special", [var("V6", "Regular", 400)], category="C1", archived=True),
          item("I6", "Dog Treat", [var("V7", "Regular", 300)]))
    return f


def _connect(client, h):
    url = client.post("/api/square/connect", headers=h).json()["url"]
    q = parse_qs(urlparse(url).query)
    assert q["client_id"] == ["sq-app"] and "ITEMS_READ" in q["scope"][0]
    r = client.get("/api/square/callback", params={"state": q["state"][0], "code": "good-code"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("/app/square?connected=1"), r.headers.get("location")
    return q["state"][0]


def _menu(client, h):
    return {i["name"]: i for s in client.get("/api/menu", headers=h).json()["sections"] for i in s["items"]}


def _setup(client, fake, template="blank", mode="add"):
    owner = sign_up(client, template=template)
    h = auth(owner["token"])
    _connect(client, h)
    r = client.post("/api/square/location", headers=h, json={"location_id": "L1", "mode": mode})
    assert r.status_code == 200, r.text
    return owner, h, r.json()


def test_not_switched_on_without_credentials(client, monkeypatch):
    for k in ("SQUARE_APPLICATION_ID", "SQUARE_APPLICATION_SECRET", "SQUARE_TOKEN_KEY"):
        monkeypatch.delenv(k, raising=False)
    h = auth(sign_up(client)["token"])
    assert client.get("/api/square", headers=h).json()["available"] is False
    assert client.post("/api/square/connect", headers=h).status_code == 503


def test_connect_and_import(client, fake):
    owner, h, counts = _setup(client, fake)
    assert counts == {"added": 4, "updated": 0, "removed": 0}
    menu = _menu(client, h)
    assert set(menu) == {"Single Cone", "Milkshake", "Sundae", "Dog Treat"}    # not Downtown Only, not archived
    assert menu["Single Cone"]["prices"] == [{"label": "", "amount": 5.75}]
    assert menu["Single Cone"]["description"] == "One scoop."
    assert menu["Milkshake"]["prices"] == [{"label": "Regular", "amount": 7.25}, {"label": "Large", "amount": 8.75}]
    assert menu["Sundae"]["square_sold_out"] is True and menu["Sundae"]["is_sold_out"] is False
    sections = [s["name"] for s in client.get("/api/menu", headers=h).json()["sections"]]
    assert {"Cones & Cups", "Shakes", "Menu"} <= set(sections)                 # uncategorized lands in "Menu"
    st = client.get("/api/square", headers=h).json()
    assert st["connected"] and st["merchant_name"] == "Shop A on Square" and st["location_name"] == "Boardwalk"
    assert st["linked_items"] == 4 and fake.searches[-1].get("include_deleted_objects") is True


def test_add_keeps_the_existing_menu_and_replace_clears_it(client, fake):
    _, h, _ = _setup(client, fake, template="coffee", mode="add")
    assert "Latte" in _menu(client, h)
    owner2 = sign_up(client, email="b@x.test", template="coffee")
    h2 = auth(owner2["token"])
    _connect(client, h2)
    client.post("/api/square/location", headers=h2, json={"location_id": "L1", "mode": "replace"})
    assert "Latte" not in _menu(client, h2) and "Milkshake" in _menu(client, h2)


def test_tokens_are_stored_encrypted(client, fake):
    from app.db import SessionLocal
    from app.models import SquareConnection
    _setup(client, fake)
    db = SessionLocal()
    conn = db.query(SquareConnection).one()
    assert "acc-" not in conn.access_token and "ref-1" not in conn.refresh_token
    db.close()


def test_sold_out_from_square_reaches_customers(client, fake):
    owner, h, _ = _setup(client, fake)
    pub = client.get(f"/api/public/menu/{owner['store']['public_id']}").json()
    sundae = next(i for s in pub["sections"] for i in s["items"] if i["name"] == "Sundae")
    assert sundae["is_sold_out"] is True
    # One size out: that size leaves the price list; the item stays on.
    fake.put(item("I2", "Milkshake", [var("V2", "Regular", 725), var("V3", "Large", 875, sold_out_at="L1", ordinal=1)], category="C2"))
    client.post("/api/square/sync", headers=h)
    shake = _menu(client, h)["Milkshake"]
    assert shake["prices"] == [{"label": "", "amount": 7.25}] and shake["square_sold_out"] is False


def test_updates_ask_only_for_changes_and_apply_them(client, fake):
    owner, h, _ = _setup(client, fake)
    pid = owner["store"]["public_id"]
    tag = client.get(f"/api/public/menu/{pid}").headers["etag"]
    cursor = str(fake.clock)
    fake.put(item("I1", "Single Cone", [var("V1", "Regular", 600)], category="C1", description="One scoop."),
             item("I7", "Float", [var("V8", "Regular", 650)], category="C2"),
             category("C2", "Shakes & Floats"))
    fake.delete("I6")
    r = client.post("/api/square/sync", headers=h).json()
    assert r == {"added": 1, "updated": 1, "removed": 1}
    assert fake.searches[-1]["begin_time"] == cursor
    menu = _menu(client, h)
    assert menu["Single Cone"]["prices"][0]["amount"] == 6.0 and "Float" in menu and "Dog Treat" not in menu
    assert "Shakes & Floats" in [s["name"] for s in client.get("/api/menu", headers=h).json()["sections"]]
    assert client.get(f"/api/public/menu/{pid}", headers={"If-None-Match": tag}).status_code == 200


def test_paging_through_a_big_catalog(client, fake):
    fake.put(*[item(f"X{n}", f"Extra {n}", [var(f"XV{n}", "Regular", 100 + n)], category="C1") for n in range(10)])
    _, h, counts = _setup(client, fake)
    assert counts["added"] == 14 and len([s for s in fake.searches if s.get("cursor")]) >= 4


def test_square_owns_name_price_description_and_menu_control_keeps_the_rest(client, fake):
    _, h, _ = _setup(client, fake)
    cone = _menu(client, h)["Single Cone"]
    for bad in ({"name": "Mine"}, {"prices": [{"label": "", "amount": 1}]}, {"description": "x"}):
        assert client.patch(f"/api/items/{cone['id']}", headers=h, json=bad).status_code == 409, bad
    assert client.delete(f"/api/items/{cone['id']}", headers=h).status_code == 409
    r = client.patch(f"/api/items/{cone['id']}", headers=h, json={"tags": ["New"], "allergens": ["milk"], "is_featured": True, "is_hidden": False})
    assert r.status_code == 200 and r.json()["tags"] == ["New"]
    client.post("/api/square/sync", headers=h, params={"full": True})
    assert _menu(client, h)["Single Cone"]["allergens"] == ["milk"]       # a sync doesn't wipe Menu Control's own fields


def test_stale_token_is_renewed_and_a_revoked_one_asks_to_reconnect(client, fake):
    from datetime import datetime, timedelta
    from app.db import SessionLocal
    from app.models import SquareConnection
    _, h, _ = _setup(client, fake)
    db = SessionLocal()
    db.query(SquareConnection).one().token_refreshed_at = datetime.utcnow() - timedelta(days=7)
    db.commit()
    db.close()
    client.post("/api/square/sync", headers=h)
    assert fake.refreshes == 1
    fake.valid_tokens.clear()                       # Square stops accepting Menu Control
    assert client.post("/api/square/sync", headers=h).status_code == 502
    assert client.get("/api/square", headers=h).json()["needs_reconnect"] is True


def test_bad_or_reused_state_is_refused(client, fake):
    h = auth(sign_up(client)["token"])
    r = client.get("/api/square/callback", params={"state": "made-up", "code": "good-code"}, follow_redirects=False)
    assert r.headers["location"].endswith("?error=expired")
    state = _connect(client, h)
    r = client.get("/api/square/callback", params={"state": state, "code": "good-code"}, follow_redirects=False)
    assert r.headers["location"].endswith("?error=expired")
    url = client.post("/api/square/connect", headers=h).json()["url"]
    st = parse_qs(urlparse(url).query)["state"][0]
    r = client.get("/api/square/callback", params={"state": st, "error": "access_denied"}, follow_redirects=False)
    assert r.headers["location"].endswith("?error=declined")


def test_location_must_belong_to_the_account(client, fake):
    h = auth(sign_up(client)["token"])
    _connect(client, h)
    assert [l["name"] for l in client.get("/api/square/locations", headers=h).json()] == ["Boardwalk", "Downtown"]
    assert client.post("/api/square/location", headers=h, json={"location_id": "NOPE", "mode": "add"}).status_code == 404


def _signed(body: bytes, url="https://menucontrol.example/api/square/webhook", key="whsec"):
    return base64.b64encode(hmac.new(key.encode(), url.encode() + body, hashlib.sha256).digest()).decode()


def test_webhook_needs_a_valid_signature_and_syncs_that_merchant(client, fake):
    _, h, _ = _setup(client, fake)
    fake.put(item("I8", "Banana Split", [var("V9", "Regular", 1000)], category="C2"))
    body = json.dumps({"type": "catalog.version.updated", "merchant_id": "MERCH1"}).encode()
    assert client.post("/api/square/webhook", content=body, headers={"x-square-hmacsha256-signature": "nope"}).status_code == 403
    assert client.post("/api/square/webhook", content=body, headers={"x-square-hmacsha256-signature": _signed(body, key="wrong")}).status_code == 403
    r = client.post("/api/square/webhook", content=body, headers={"x-square-hmacsha256-signature": _signed(body)})
    assert r.status_code == 200
    assert "Banana Split" in _menu(client, h)


def test_disconnect_keeps_the_items_as_ordinary_ones(client, fake):
    _, h, _ = _setup(client, fake)
    assert client.delete("/api/square", headers=h).json() == {"connected": False}
    assert fake.revoked == ["MERCH1"]
    cone = _menu(client, h)["Single Cone"]
    assert cone["square_item_id"] is None
    assert client.patch(f"/api/items/{cone['id']}", headers=h, json={"name": "Our Cone"}).status_code == 200


def test_one_store_cannot_see_or_use_anothers_square(client, fake):
    owner_a, ha, _ = _setup(client, fake)
    hb = auth(sign_up(client, email="b@x.test", store_name="Shop B")["token"])
    assert client.get("/api/square", headers=hb).json()["connected"] is False
    for method, path in (("get", "/api/square/locations"), ("post", "/api/square/sync"), ("delete", "/api/square")):
        assert getattr(client, method)(path, headers=hb).status_code == 404, path
    assert client.post("/api/square/location", headers=hb, json={"location_id": "L1", "mode": "add"}).status_code == 404
    assert fake.revoked == [] and client.get("/api/square", headers=ha).json()["connected"] is True


def test_menu_builder_categories_do_not_make_duplicate_sections(client, fake):
    """Square's menu builder adds MENU_CATEGORY copies beside ordinary
    categories; an item in both lands in the ordinary one's section."""
    menu_cat = {"id": "M1", "type": "CATEGORY", "category_data": {"name": "Shakes", "category_type": "MENU_CATEGORY",
                                                                   "is_top_level": True}}
    shake = item("I7", "Malt", [var("V8", "Regular", 800)])
    shake["item_data"]["categories"] = [{"id": "M1"}, {"id": "C2"}]          # the menu copy first
    only_menu = item("I9", "Float", [var("V10", "Regular", 600)])
    only_menu["item_data"]["categories"] = [{"id": "M1"}]
    fake.put(menu_cat, shake, only_menu)
    _, h, _ = _setup(client, fake)
    sections = client.get("/api/menu", headers=h).json()["sections"]
    by_item = {i["name"]: s["name"] for s in sections for i in s["items"]}
    assert by_item["Malt"] == by_item["Milkshake"] == "Shakes"
    assert by_item["Float"] == "Shakes"                                       # nothing ordinary: the menu one
    malt_section = next(s for s in sections if any(i["name"] == "Malt" for i in s["items"]))
    assert any(i["name"] == "Milkshake" for i in malt_section["items"])       # one section, not two named Shakes


def test_revoking_in_square_stops_the_sync_and_asks_to_reconnect(client, fake):
    _, h, _ = _setup(client, fake)
    body = json.dumps({"type": "oauth.authorization.revoked", "merchant_id": "MERCH1",
                       "data": {"type": "revocation", "object": {"revocation": {"revoker_type": "MERCHANT"}}}}).encode()
    assert client.post("/api/square/webhook", content=body, headers={"x-square-hmacsha256-signature": "nope"}).status_code == 403
    assert client.post("/api/square/webhook", content=body, headers={"x-square-hmacsha256-signature": _signed(body)}).status_code == 200
    st = client.get("/api/square", headers=h).json()
    assert st["needs_reconnect"] is True and "Square account" in st["last_error"]
    assert len(_menu(client, h)) == 4                                          # the items stay
    other = json.dumps({"type": "oauth.authorization.revoked", "merchant_id": "SOMEONE-ELSE"}).encode()
    client.post("/api/square/webhook", content=other, headers={"x-square-hmacsha256-signature": _signed(other)})


def _fnb(obj, *standard, custom=()):
    """Give a Square item food and beverage ingredients, as Square lists them."""
    obj["item_data"]["product_type"] = "FOOD_AND_BEV"
    obj["item_data"]["food_and_beverage_details"] = {"ingredients": (
        [{"type": "STANDARD", "standard_name": s} for s in standard]
        + [{"type": "CUSTOM", "custom_name": c} for c in custom])}
    return obj


def test_square_ingredients_become_menu_control_allergens():
    from app.square import square_allergens
    sa = lambda *std, custom=(): square_allergens(_fnb(item("X", "X", []), *std, custom=custom)["item_data"])
    assert sa("MILK", "EGGS", "TREE_NUTS") == ["milk", "eggs", "tree_nuts"]
    # Square's one "Gluten" doesn't say wheat or not: both, to be safe.
    assert sa("GLUTEN") == ["wheat", "gluten"]
    assert sa("CRUSTACEANS", "MOLLUSCS") == ["shellfish"]
    # The EU four Menu Control doesn't have are left out.
    assert sa("CELERY", "LUPIN", "MUSTARD", "SULPHITES") == []
    # A seller's own ingredients count when they name one Menu Control has.
    assert sa(custom=("Coconut", "Red 40", "yellow 5", "Blue #1", "Dairy", "Cinnamon")) == ["milk", "coconut", "red_40", "yellow_5_6", "blue_1"]
    assert square_allergens({}) == [] and square_allergens({"food_and_beverage_details": {}}) == []


def test_allergens_from_square_reach_customers_beside_the_owners_own(client, fake):
    fake.put(_fnb(item("I1", "Single Cone", [var("V1", "Regular", 575)], category="C1"), "MILK", "GLUTEN"))
    owner, h, _ = _setup(client, fake)
    pid = owner["store"]["public_id"]
    public = lambda: next(i for s in client.get(f"/api/public/menu/{pid}").json()["sections"] for i in s["items"] if i["name"] == "Single Cone")
    cone = _menu(client, h)["Single Cone"]
    assert cone["allergens"] == [] and cone["square_allergens"] == ["milk", "wheat", "gluten"]
    assert public()["allergens"] == ["milk", "wheat", "gluten"]
    # The owner ticks one Square doesn't have (Square has no coconut).
    client.patch(f"/api/items/{cone['id']}", headers=h, json={"allergens": ["coconut", "milk"]})
    assert public()["allergens"] == ["coconut", "milk", "wheat", "gluten"]
    # Square drops gluten and milk: they go, but the owner's own milk tick stays.
    fake.put(_fnb(item("I1", "Single Cone", [var("V1", "Regular", 575)], category="C1"), "EGGS"))
    client.post("/api/square/sync", headers=h)
    assert _menu(client, h)["Single Cone"]["square_allergens"] == ["eggs"]
    assert public()["allergens"] == ["coconut", "milk", "eggs"]


def test_disconnecting_keeps_squares_allergens_as_the_items_own(client, fake):
    fake.put(_fnb(item("I1", "Single Cone", [var("V1", "Regular", 575)], category="C1"), "PEANUTS"))
    _, h, _ = _setup(client, fake)
    cone = _menu(client, h)["Single Cone"]
    client.patch(f"/api/items/{cone['id']}", headers=h, json={"allergens": ["milk"]})
    client.delete("/api/square", headers=h)
    cone = _menu(client, h)["Single Cone"]
    assert cone["allergens"] == ["milk", "peanuts"] and cone["square_allergens"] == []
