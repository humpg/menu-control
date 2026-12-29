"""One shop must never reach another's menu. Shop A signs in and uses
every editor route with shop B's real ids; each one must answer 404 (the
same as an id that doesn't exist) and leave B's menu exactly as it was."""
from conftest import auth


def _menu(client, who):
    return client.get("/api/menu", headers=auth(who["token"])).json()


def test_every_editor_route_refuses_another_stores_ids(client, two_stores):
    a, b = two_stores
    before = _menu(client, b)
    b_section = before["sections"][0]
    b_item = b_section["items"][0]
    a_section = _menu(client, a)["sections"][0]
    h = auth(a["token"])

    attempts = [
        ("patch", f"/api/sections/{b_section['id']}", {"name": "Mine now"}),
        ("delete", f"/api/sections/{b_section['id']}", None),
        ("post", f"/api/sections/{b_section['id']}/items/order", {"ids": [i["id"] for i in b_section["items"]]}),
        ("patch", f"/api/items/{b_item['id']}", {"is_sold_out": True}),
        ("delete", f"/api/items/{b_item['id']}", None),
        ("post", "/api/items", {"section_id": b_section["id"], "name": "Planted"}),
        # A's own item, moved into B's section.
        ("post", f"/api/items/{a_section['items'][0]['id']}/move", {"section_id": b_section["id"]}),
        # B's item, moved into A's section.
        ("post", f"/api/items/{b_item['id']}/move", {"section_id": a_section["id"]}),
    ]
    for method, path, body in attempts:
        kwargs = {"headers": h}
        if body is not None:
            kwargs["json"] = body
        r = getattr(client, method)(path, **kwargs)
        assert r.status_code == 404, (method, path, r.status_code, r.text)

    # Reordering takes ids from the caller; B's ids in A's list are refused.
    r = client.post("/api/sections/order", headers=h, json={"ids": [s["id"] for s in before["sections"]]})
    assert r.status_code == 400

    assert _menu(client, b) == before


def test_menus_only_list_their_own_rows(client, two_stores):
    a, b = two_stores
    a_ids = {i["id"] for s in _menu(client, a)["sections"] for i in s["items"]}
    b_ids = {i["id"] for s in _menu(client, b)["sections"] for i in s["items"]}
    assert a_ids and b_ids and not (a_ids & b_ids)


def test_public_menu_is_per_store(client, two_stores):
    a, b = two_stores
    pa = client.get(f"/api/public/menu/{a['store']['public_id']}").json()
    pb = client.get(f"/api/public/menu/{b['store']['public_id']}").json()
    assert pa["store"]["name"] == "Shop A" and pb["store"]["name"] == "Shop B"
    assert {s["name"] for s in pa["sections"]}.isdisjoint({s["name"] for s in pb["sections"]})
    assert client.get("/api/public/menu/notarealid00").status_code == 404
