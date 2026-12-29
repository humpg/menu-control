import json

from conftest import auth, sign_up

CSV = """section,name,description,prices,tags,allergens,sold_out,featured
Cones,Kiddie,,4.25,,,,
Cones,Double,,Cup 7.50; Waffle cone $8.95,,,,yes
Flavors,Vanilla,Classic.,,,Milk; Eggs,,
Flavors,Raspberry Sorbet,,,Vegan; GF,,yes,
Flavors,Rainbow Sherbet,,,,dairy; red 40; Yellow 5 & 6; blue_1,,
"""


def _imp(client, h, text, fmt="csv", mode="add", dry_run=True):
    return client.post("/api/menu/import", headers=h, json={"format": fmt, "text": text, "mode": mode, "dry_run": dry_run})


def _menu(client, h):
    return client.get("/api/menu", headers=h).json()["sections"]


def test_csv_preview_writes_nothing_then_import_writes_it(client):
    h = auth(sign_up(client, template="blank")["token"])
    before = _menu(client, h)
    r = _imp(client, h, CSV).json()
    assert r["imported"] is False and r["problems"] == []
    assert [(s["name"], s["items"]) for s in r["preview"]["sections"]] == [("Cones", 2), ("Flavors", 3)]
    assert _menu(client, h) == before
    assert _imp(client, h, CSV, dry_run=False).json()["imported"] is True
    secs = {s["name"]: s for s in _menu(client, h)}
    assert "Menu" in secs                                   # "add" keeps the template's section
    double = next(i for i in secs["Cones"]["items"] if i["name"] == "Double")
    assert double["prices"] == [{"label": "Cup", "amount": 7.5}, {"label": "Waffle cone", "amount": 8.95}]
    assert double["is_featured"] is True
    flav = {i["name"]: i for i in secs["Flavors"]["items"]}
    assert flav["Vanilla"]["allergens"] == ["milk", "eggs"] and flav["Vanilla"]["description"] == "Classic."
    assert flav["Raspberry Sorbet"]["tags"] == ["Vegan", "GF"] and flav["Raspberry Sorbet"]["is_sold_out"] is True
    assert flav["Rainbow Sherbet"]["allergens"] == ["milk", "red_40", "yellow_5_6", "blue_1"]


def test_replace_clears_the_old_menu(client):
    h = auth(sign_up(client, template="coffee")["token"])
    _imp(client, h, CSV, mode="replace", dry_run=False)
    assert [s["name"] for s in _menu(client, h)] == ["Cones", "Flavors"]


def test_problems_block_the_import_and_say_where(client):
    h = auth(sign_up(client, template="blank")["token"])
    bad = "section,name,prices,allergens\nCones,,4.25,\nCones,Kiddie,four dollars,\nCones,Single,4,glitter\n"
    r = _imp(client, h, bad, dry_run=False).json()
    assert r["imported"] is False and r["problem_count"] == 3
    assert any("Line 3" in p and "four dollars" in p for p in r["problems"])
    assert any("glitter" in p for p in r["problems"])
    assert any("Line 2" in p and "needs a name" in p for p in r["problems"])
    assert [s["name"] for s in _menu(client, h)] == ["Menu"]


def test_csv_needs_a_header_and_json_needs_sections(client):
    h = auth(sign_up(client)["token"])
    assert _imp(client, h, "Kiddie,4.25\n").status_code == 400
    assert _imp(client, h, "{}", fmt="json").status_code == 400
    assert _imp(client, h, "not json", fmt="json").status_code == 400
    assert _imp(client, h, "x", fmt="xlsx").status_code == 400


def test_json_with_theme(client):
    h = auth(sign_up(client, template="blank")["token"])
    data = {"theme": {"primary": "#2C3D83", "accent": "#F295BF", "background": "#F5F3EE", "text": "#444455",
                      "heading_font": "gelasio", "body_font": "carlito"},
            "sections": [{"name": "Today's Features", "items": [
                {"name": "Milk & Cookies Cheesecake", "allergens": ["milk", "eggs", "wheat"], "tags": ["Feature"]}]}]}
    r = _imp(client, h, json.dumps(data), fmt="json", mode="replace", dry_run=False).json()
    assert r["imported"] and r["preview"]["theme"] is True
    me = client.get("/api/me", headers=h).json()
    assert me["store"]["theme"]["heading_font"] == "gelasio"
    assert _menu(client, h)[0]["items"][0]["allergens"] == ["milk", "eggs", "wheat"]


def test_import_moves_the_public_menu_and_only_touches_this_store(client, two_stores):
    a, b = two_stores
    tag = client.get(f"/api/public/menu/{b['store']['public_id']}").headers["etag"]
    _imp(client, auth(a["token"]), CSV, mode="replace", dry_run=False)
    assert client.get(f"/api/public/menu/{b['store']['public_id']}", headers={"If-None-Match": tag}).status_code == 304
    assert "Espresso" in [s["name"] for s in _menu(client, auth(b["token"]))]


def test_too_many_sections_is_refused(client):
    h = auth(sign_up(client)["token"])
    rows = "section,name\n" + "".join(f"S{n},Item\n" for n in range(41))
    r = _imp(client, h, rows, dry_run=False).json()
    assert r["imported"] is False and any("40 sections" in p for p in r["problems"])
