from conftest import auth, sign_up


def _setup(client, template="blank"):
    out = sign_up(client, template=template)
    h = auth(out["token"])
    menu = client.get("/api/menu", headers=h).json()
    return out, h, menu


def test_create_edit_and_delete_items(client):
    out, h, menu = _setup(client)
    sid = menu["sections"][0]["id"]
    r = client.post("/api/items", headers=h, json={
        "section_id": sid, "name": " Cold Brew ", "description": "",
        "prices": [{"label": "16 oz", "amount": 4.756}], "tags": ["New", "new", " Vegan "],
        "allergens": ["milk", "milk"]})
    assert r.status_code == 200, r.text
    item = r.json()
    assert item["name"] == "Cold Brew" and item["description"] is None
    assert item["prices"] == [{"label": "16 oz", "amount": 4.76}]
    assert item["tags"] == ["New", "Vegan"] and item["allergens"] == ["milk"]

    r = client.patch(f"/api/items/{item['id']}", headers=h, json={"is_sold_out": True, "description": "Steeped 18 hours."})
    assert r.json()["is_sold_out"] is True and r.json()["description"] == "Steeped 18 hours."
    # A partial update leaves the rest alone.
    assert r.json()["prices"] == [{"label": "16 oz", "amount": 4.76}]
    # Clearing a description.
    assert client.patch(f"/api/items/{item['id']}", headers=h, json={"description": None}).json()["description"] is None

    assert client.delete(f"/api/items/{item['id']}", headers=h).status_code == 200
    assert client.get("/api/menu", headers=h).json()["sections"][0]["items"] == []


def test_item_validation(client):
    out, h, menu = _setup(client)
    sid = menu["sections"][0]["id"]
    bad = [
        {"name": ""}, {"name": "   "}, {"name": "x" * 81},
        {"prices": [{"label": "", "amount": -1}]},
        {"prices": [{"label": "", "amount": 1}] * 7},
        {"allergens": ["glitter"]},
        {"tags": ["x" * 21]}, {"tags": [f"t{n}" for n in range(9)]},
        {"description": "x" * 301},
    ]
    for b in bad:
        body = {"section_id": sid, "name": "Ok", **b}
        assert client.post("/api/items", headers=h, json=body).status_code == 422, b


def test_reorder_sections_and_items(client):
    out, h, menu = _setup(client, "bakery")
    ids = [s["id"] for s in menu["sections"]]
    r = client.post("/api/sections/order", headers=h, json={"ids": list(reversed(ids))})
    assert [s["id"] for s in r.json()["sections"]] == list(reversed(ids))
    assert client.post("/api/sections/order", headers=h, json={"ids": ids[:1]}).status_code == 400

    s0 = r.json()["sections"][0]
    iids = [i["id"] for i in s0["items"]]
    r = client.post(f"/api/sections/{s0['id']}/items/order", headers=h, json={"ids": iids[::-1]})
    assert [i["id"] for i in r.json()["sections"][0]["items"]] == iids[::-1]


def test_move_item_between_sections(client):
    out, h, menu = _setup(client, "coffee")
    src, dst = menu["sections"][0], menu["sections"][1]
    moving = src["items"][0]
    r = client.post(f"/api/items/{moving['id']}/move", headers=h, json={"section_id": dst["id"], "position": 0})
    sections = {s["id"]: s for s in r.json()["sections"]}
    assert sections[dst["id"]]["items"][0]["id"] == moving["id"]
    assert moving["id"] not in [i["id"] for i in sections[src["id"]]["items"]]
    assert [i["position"] for i in sections[dst["id"]]["items"]] == list(range(len(sections[dst["id"]]["items"])))


def test_deleting_a_section_deletes_its_items(client):
    out, h, menu = _setup(client, "coffee")
    s = menu["sections"][0]
    assert client.delete(f"/api/sections/{s['id']}", headers=h).status_code == 200
    from app.db import SessionLocal
    from app.models import Item
    db = SessionLocal()
    assert db.query(Item).filter(Item.section_id == s["id"]).count() == 0
    db.close()


def test_store_settings(client):
    out, h, _ = _setup(client)
    r = client.patch("/api/store", headers=h, json={"name": "New Name", "sold_out_display": "hide",
                                                    "timezone": "America/Chicago"})
    assert r.status_code == 200 and r.json()["name"] == "New Name"
    for bad in ({"sold_out_display": "blink"}, {"timezone": "Mars/Olympus"}, {"name": ""}):
        assert client.patch("/api/store", headers=h, json=bad).status_code == 422, bad


def test_public_menu_leaves_out_hidden_and_follows_sold_out_setting(client):
    out, h, menu = _setup(client, "coffee")
    pid = out["store"]["public_id"]
    s0, s1 = menu["sections"][0], menu["sections"][1]
    client.patch(f"/api/sections/{s1['id']}", headers=h, json={"is_hidden": True})
    hidden, sold = s0["items"][0], s0["items"][1]
    client.patch(f"/api/items/{hidden['id']}", headers=h, json={"is_hidden": True})
    client.patch(f"/api/items/{sold['id']}", headers=h, json={"is_sold_out": True})

    pub = client.get(f"/api/public/menu/{pid}").json()
    names = [s["name"] for s in pub["sections"]]
    assert s1["name"] not in names
    items = {i["name"]: i for i in pub["sections"][0]["items"]}
    assert hidden["name"] not in items
    assert items[sold["name"]]["is_sold_out"] is True        # "strike": shown, marked
    assert "position" not in items[sold["name"]] and "is_hidden" not in items[sold["name"]]

    client.patch("/api/store", headers=h, json={"sold_out_display": "hide"})
    pub = client.get(f"/api/public/menu/{pid}").json()
    assert sold["name"] not in [i["name"] for i in pub["sections"][0]["items"]]
