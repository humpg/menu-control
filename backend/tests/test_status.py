"""An item's four states: available, sold out, coming soon, hidden."""
from conftest import auth, sign_up


def _staff(client, owner, pin="2468"):
    ho = auth(owner["token"])
    link = client.post("/api/staff-link", headers=ho, json={"pin": pin}).json()["token"]
    tok = client.post(f"/api/staff/{link}/unlock", json={"pin": pin}).json()["token"]
    return auth(tok)


def _find(sections, name):
    return next(i for s in sections for i in s["items"] if i["name"] == name)


def _public(client, owner):
    return client.get(f"/api/public/menu/{owner['store']['public_id']}").json()["sections"]


def test_staff_moves_an_item_through_every_state(client):
    owner = sign_up(client, template="coffee")
    h = _staff(client, owner)
    latte = _find(client.get("/api/staff-menu", headers=h).json()["sections"], "Latte")
    assert latte["status"] == "available"
    for status, sold, soon, hidden in [("sold_out", True, False, False), ("coming_soon", False, True, False),
                                       ("hidden", False, False, True), ("available", False, False, False)]:
        r = client.patch(f"/api/staff-items/{latte['id']}", headers=h, json={"status": status}).json()
        assert (r["status"], r["is_sold_out"], r["is_coming_soon"], r["is_hidden"]) == (status, sold, soon, hidden)
        pub = [i for s in _public(client, owner) for i in s["items"] if i["name"] == "Latte"]
        if status == "hidden":
            assert pub == []
        else:
            assert (pub[0]["is_sold_out"], pub[0]["is_coming_soon"]) == (sold, soon)
    assert client.patch(f"/api/staff-items/{latte['id']}", headers=h, json={"status": "deleted"}).status_code == 422


def test_hidden_items_stay_on_the_staff_phone_so_they_can_come_back(client):
    owner = sign_up(client, template="coffee")
    h = _staff(client, owner)
    item = _find(client.get("/api/menu", headers=auth(owner["token"])).json()["sections"], "Chai Latte")
    client.patch(f"/api/items/{item['id']}", headers=auth(owner["token"]), json={"is_hidden": True})
    staff_item = _find(client.get("/api/staff-menu", headers=h).json()["sections"], "Chai Latte")
    assert staff_item["status"] == "hidden"
    client.patch(f"/api/staff-items/{item['id']}", headers=h, json={"status": "available"})
    assert _find(_public(client, owner), "Chai Latte")["is_sold_out"] is False


def test_an_older_phone_saying_back_on_clears_coming_soon(client):
    owner = sign_up(client, template="coffee")
    h = _staff(client, owner)
    mocha = _find(client.get("/api/staff-menu", headers=h).json()["sections"], "Peppermint Mocha")
    assert mocha["status"] == "coming_soon"                     # from the template
    r = client.patch(f"/api/staff-items/{mocha['id']}", headers=h, json={"is_sold_out": False}).json()
    assert r["status"] == "available"


def test_coming_soon_shows_even_when_sold_out_items_are_taken_off(client):
    owner = sign_up(client, template="coffee")
    ho = auth(owner["token"])
    client.patch("/api/store", headers=ho, json={"sold_out_display": "hide"})
    names = [i["name"] for s in _public(client, owner) for i in s["items"]]
    assert "Peppermint Mocha" in names
    mocha = _find(_public(client, owner), "Peppermint Mocha")
    assert mocha["is_coming_soon"] and not mocha["is_sold_out"]


def test_owner_switches_keep_sold_out_and_coming_soon_apart(client):
    owner = sign_up(client, template="coffee")
    ho = auth(owner["token"])
    item = _find(client.get("/api/menu", headers=ho).json()["sections"], "Latte")
    r = client.patch(f"/api/items/{item['id']}", headers=ho, json={"is_coming_soon": True}).json()
    assert r["status"] == "coming_soon"
    r = client.patch(f"/api/items/{item['id']}", headers=ho, json={"is_sold_out": True}).json()
    assert r["status"] == "sold_out" and r["is_coming_soon"] is False
    r = client.patch(f"/api/items/{item['id']}", headers=ho, json={"status": "coming_soon"}).json()
    assert (r["is_sold_out"], r["is_coming_soon"], r["is_hidden"]) == (False, True, False)
    assert client.patch(f"/api/items/{item['id']}", headers=ho, json={"status": "gone"}).status_code == 422


def test_import_reads_coming_soon(client):
    owner = sign_up(client, template="blank")
    ho = auth(owner["token"])
    csv = "section,name,sold_out,coming_soon\nToday,Pie,yes,yes\nToday,Cake,,\n"
    r = client.post("/api/menu/import", headers=ho, json={"format": "csv", "text": csv, "mode": "replace", "dry_run": False})
    assert r.json()["imported"]
    pie = _find(client.get("/api/menu", headers=ho).json()["sections"], "Pie")
    assert pie["status"] == "coming_soon" and not pie["is_sold_out"]


def test_sample_shops_rebuild_at_start_up_but_never_touch_a_real_shop(client, monkeypatch):
    from app.db import SessionLocal
    from app.models import Item, Store
    from app.sample import ensure_sample_store
    monkeypatch.setenv("SAMPLE_MENU_ID", "sampleicecrm")
    ensure_sample_store()
    db = SessionLocal()
    sample = db.query(Store).filter(Store.public_id == "sampleicecrm").one()
    db.query(Item).filter(Item.store_id == sample.id).delete()
    db.commit()
    db.close()
    ensure_sample_store()                                        # puts it back
    secs = client.get("/api/public/menu/sampleicecrm").json()["sections"]
    assert secs[0]["name"] == "Today's Features" and _find(secs, "Maple Bacon")["is_coming_soon"]
    # A real shop whose public id happens to be listed as a sample is left alone.
    owner = sign_up(client, template="blank")
    monkeypatch.setenv("SAMPLE_MENU_ID", owner["store"]["public_id"])
    ensure_sample_store()
    assert [s["name"] for s in client.get("/api/menu", headers=auth(owner["token"])).json()["sections"]] == ["Menu"]
