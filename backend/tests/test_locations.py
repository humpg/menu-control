"""Locations: one menu, each location with its own marks, prices, screens,
website id and staff phones."""
from conftest import auth, pair_tv, sign_up


def _locs(client, h):
    return client.get("/api/locations", headers=h).json()


def _pub(client, pid, headers=None):
    return client.get(f"/api/public/menu/{pid}", headers=headers or {})


def _item(menu, name):
    return next(i for s in menu["sections"] for i in s["items"] if i["name"] == name)


def _staff(client, owner, pin="2468"):
    ho = auth(owner["token"])
    link = client.post("/api/staff-link", headers=ho, json={"pin": pin}).json()["token"]
    return auth(client.post(f"/api/staff/{link}/unlock", json={"pin": pin}).json()["token"])


def _two(client, template="coffee"):
    owner = sign_up(client, template=template, store_name="Lantern")
    h = auth(owner["token"])
    main = _locs(client, h)[0]
    down = client.post("/api/locations", headers=h, json={"name": "Downtown"}).json()
    return owner, h, main, down


def test_every_shop_has_a_main_location_that_keeps_its_menu_id(client):
    owner = sign_up(client)
    locs = _locs(client, auth(owner["token"]))
    assert len(locs) == 1 and locs[0]["is_primary"] and locs[0]["public_id"] == owner["store"]["public_id"]


def test_each_location_has_its_own_marks_and_prices(client):
    owner, h, main, down = _two(client)
    latte = _item(client.get("/api/menu", headers=h).json(), "Latte")
    # Sold out downtown only.
    r = client.put(f"/api/locations/{down['id']}/items/{latte['id']}", headers=h, json={"status": "sold_out"})
    assert r.json() == {"status": "sold_out", "prices": None}
    assert _item(_pub(client, down["public_id"]).json(), "Latte")["is_sold_out"] is True
    assert _item(_pub(client, main["public_id"]).json(), "Latte")["is_sold_out"] is False
    # Its own price downtown.
    client.put(f"/api/locations/{down['id']}/items/{latte['id']}", headers=h,
               json={"prices": [{"label": "", "amount": 5.25}]})
    assert _item(_pub(client, down["public_id"]).json(), "Latte")["prices"] == [{"label": "", "amount": 5.25}]
    assert _item(_pub(client, main["public_id"]).json(), "Latte")["prices"] != [{"label": "", "amount": 5.25}]
    client.put(f"/api/locations/{down['id']}/items/{latte['id']}", headers=h, json={"own_prices": False})
    assert _item(_pub(client, down["public_id"]).json(), "Latte")["prices"] == latte["prices"]
    # Hidden at main hides it at main only.
    client.put(f"/api/locations/{main['id']}/items/{latte['id']}", headers=h, json={"status": "hidden"})
    assert "Latte" not in [i["name"] for s in _pub(client, main["public_id"]).json()["sections"] for i in s["items"]]
    assert "Latte" in [i["name"] for s in _pub(client, down["public_id"]).json()["sections"] for i in s["items"]]
    # The main location keeps the menu's own prices.
    assert client.put(f"/api/locations/{main['id']}/items/{latte['id']}", headers=h,
                      json={"prices": [{"label": "", "amount": 1}]}).status_code == 400
    states = client.get(f"/api/locations/{down['id']}/items", headers=h).json()
    assert states[str(latte["id"])]["status"] == "sold_out"


def test_a_location_change_reaches_its_website_menu_etag(client):
    owner, h, main, down = _two(client)
    latte = _item(client.get("/api/menu", headers=h).json(), "Latte")
    tag = _pub(client, down["public_id"]).headers["etag"]
    assert _pub(client, down["public_id"], {"If-None-Match": tag}).status_code == 304
    client.put(f"/api/locations/{down['id']}/items/{latte['id']}", headers=h, json={"status": "coming_soon"})
    assert _pub(client, down["public_id"], {"If-None-Match": tag}).status_code == 200
    assert _pub(client, main["public_id"]).headers["etag"] != _pub(client, down["public_id"]).headers["etag"]


def test_a_screen_shows_its_own_location(client):
    owner, h, main, down = _two(client)
    latte = _item(client.get("/api/menu", headers=h).json(), "Latte")
    client.put(f"/api/locations/{down['id']}/items/{latte['id']}", headers=h, json={"status": "sold_out"})
    screen, tv = pair_tv(client, owner, name="Downtown counter")
    assert _item(client.get(f"/api/tv/screen/{tv}").json()["menu"], "Latte")["is_sold_out"] is False
    r = client.patch(f"/api/screens/{screen['id']}", headers=h, json={"location_id": down["id"]})
    assert r.json()["location_id"] == down["id"]
    assert _item(client.get(f"/api/tv/screen/{tv}").json()["menu"], "Latte")["is_sold_out"] is True
    # Removing the location moves the screen back to the main one.
    assert client.delete(f"/api/locations/{down['id']}", headers=h).status_code == 200
    assert client.get("/api/screens", headers=h).json()[0]["location_id"] is None
    assert _item(client.get(f"/api/tv/screen/{tv}").json()["menu"], "Latte")["is_sold_out"] is False
    assert _pub(client, down["public_id"]).status_code == 404


def test_staff_phones_work_at_their_location(client):
    owner, h, main, down = _two(client)
    hs = _staff(client, owner)
    menu = client.get("/api/staff-menu", headers=hs).json()
    assert menu["location"]["id"] == main["id"] and {l["name"] for l in menu["locations"]} == {"Lantern", "Downtown"}
    assert client.post("/api/staff-location", headers=hs, json={"location_id": down["id"]}).json()["name"] == "Downtown"
    latte = _item(client.get("/api/staff-menu", headers=hs).json(), "Latte")
    r = client.patch(f"/api/staff-items/{latte['id']}", headers=hs, json={"status": "sold_out"}).json()
    assert r["status"] == "sold_out"
    assert _item(_pub(client, down["public_id"]).json(), "Latte")["is_sold_out"] is True
    assert _item(_pub(client, main["public_id"]).json(), "Latte")["is_sold_out"] is False
    assert _item(client.get("/api/staff-menu", headers=hs).json(), "Latte")["is_sold_out"] is True


def test_a_staff_phone_added_item_is_coming_soon_only_where_it_was_added(client):
    owner, h, main, down = _two(client)
    client.put("/api/staff-link/adding", headers=h, json={"can_add": True})
    hs = _staff(client, owner)
    client.post("/api/staff-location", headers=hs, json={"location_id": down["id"]})
    sec = client.get("/api/staff-menu", headers=hs).json()["sections"][0]["id"]
    r = client.post("/api/staff-items", headers=hs, json={"section_id": sec, "name": "Gingerbread", "status": "coming_soon"})
    assert r.json()["status"] == "coming_soon"
    assert _item(_pub(client, down["public_id"]).json(), "Gingerbread")["is_coming_soon"] is True
    assert _item(_pub(client, main["public_id"]).json(), "Gingerbread")["is_coming_soon"] is False


def test_locations_are_kept_apart_between_shops(client, two_stores):
    a, b = two_stores
    ha, hb = auth(a["token"]), auth(b["token"])
    a_down = client.post("/api/locations", headers=ha, json={"name": "A2"}).json()
    b_item = client.get("/api/menu", headers=hb).json()["sections"][0]["items"][0]
    a_item = client.get("/api/menu", headers=ha).json()["sections"][0]["items"][0]
    assert client.put(f"/api/locations/{a_down['id']}/items/{b_item['id']}", headers=ha, json={"status": "sold_out"}).status_code == 404
    assert client.put(f"/api/locations/{a_down['id']}/items/{a_item['id']}", headers=hb, json={"status": "sold_out"}).status_code == 404
    assert client.get(f"/api/locations/{a_down['id']}/items", headers=hb).status_code == 404
    assert client.patch(f"/api/locations/{a_down['id']}", headers=hb, json={"name": "x"}).status_code == 404
    assert client.delete(f"/api/locations/{a_down['id']}", headers=hb).status_code == 404
    screen, _ = pair_tv(client, b)
    assert client.patch(f"/api/screens/{screen['id']}", headers=hb, json={"location_id": a_down["id"]}).status_code == 404
    hs = _staff(client, b)
    assert client.post("/api/staff-location", headers=hs, json={"location_id": a_down["id"]}).status_code == 404


def test_the_main_location_stays_and_names_are_checked(client):
    owner = sign_up(client)
    h = auth(owner["token"])
    main = _locs(client, h)[0]
    assert client.delete(f"/api/locations/{main['id']}", headers=h).status_code == 400
    assert client.post("/api/locations", headers=h, json={"name": "  "}).status_code == 422
    assert client.patch(f"/api/locations/{main['id']}", headers=h, json={"name": "Boardwalk"}).json()["name"] == "Boardwalk"


def test_start_up_makes_main_locations_once(client):
    from app.db import SessionLocal
    from app.locations import ensure_locations
    from app.models import Location, Store
    sign_up(client)
    db = SessionLocal()
    db.query(Location).delete()
    db.commit()
    db.close()
    ensure_locations()
    ensure_locations()
    db = SessionLocal()
    store = db.query(Store).one()
    locs = db.query(Location).all()
    assert len(locs) == 1 and locs[0].is_primary and locs[0].public_id == store.public_id
    db.close()


def test_status_and_own_price_in_one_change(client):
    owner, h, main, down = _two(client)
    latte = _item(client.get("/api/menu", headers=h).json(), "Latte")
    r = client.put(f"/api/locations/{down['id']}/items/{latte['id']}", headers=h,
                   json={"status": "coming_soon", "prices": [{"label": "", "amount": 5.5}]})
    assert r.status_code == 200, r.text
    assert r.json() == {"status": "coming_soon", "prices": [{"label": "", "amount": 5.5}]}
    pub = _item(_pub(client, down["public_id"]).json(), "Latte")
    assert pub["is_coming_soon"] and pub["prices"] == [{"label": "", "amount": 5.5}]
