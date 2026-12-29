"""Every change a customer could see moves the store's version on, and the
public menu's ETag follows it — that is what tells a TV to redraw."""
from conftest import auth, sign_up


def _etag(client, pid, etag=None):
    headers = {"If-None-Match": etag} if etag else {}
    return client.get(f"/api/public/menu/{pid}", headers=headers)


def test_unchanged_menu_answers_304(client):
    out = sign_up(client)
    pid = out["store"]["public_id"]
    r = _etag(client, pid)
    assert r.status_code == 200 and r.headers["etag"]
    r2 = _etag(client, pid, r.headers["etag"])
    assert r2.status_code == 304 and r2.content == b""


def test_every_kind_of_write_changes_the_etag(client):
    out = sign_up(client, template="coffee")
    h, pid = auth(out["token"]), out["store"]["public_id"]
    menu = client.get("/api/menu", headers=h).json()
    s0, s1 = menu["sections"][0], menu["sections"][1]
    item = s0["items"][0]
    writes = [
        lambda: client.patch(f"/api/items/{item['id']}", headers=h, json={"is_sold_out": True}),
        lambda: client.patch(f"/api/items/{item['id']}", headers=h, json={"prices": [{"label": "", "amount": 9}]}),
        lambda: client.post("/api/items", headers=h, json={"section_id": s0["id"], "name": "New"}),
        lambda: client.post(f"/api/sections/{s0['id']}/items/order", headers=h,
                            json={"ids": [i["id"] for i in reversed(client.get("/api/menu", headers=h).json()["sections"][0]["items"])]}),
        lambda: client.post(f"/api/items/{item['id']}/move", headers=h, json={"section_id": s1["id"]}),
        lambda: client.patch(f"/api/sections/{s1['id']}", headers=h, json={"name": "Renamed"}),
        lambda: client.post("/api/sections", headers=h, json={"name": "Specials"}),
        lambda: client.post("/api/sections/order", headers=h,
                            json={"ids": [s["id"] for s in reversed(client.get("/api/menu", headers=h).json()["sections"])]}),
        lambda: client.delete(f"/api/items/{item['id']}", headers=h),
        lambda: client.delete(f"/api/sections/{s1['id']}", headers=h),
        lambda: client.patch("/api/store", headers=h, json={"name": "Renamed shop"}),
        lambda: client.patch("/api/store", headers=h, json={"sold_out_display": "hide"}),
    ]
    etag = _etag(client, pid).headers["etag"]
    for n, write in enumerate(writes):
        assert write().status_code == 200, n
        r = _etag(client, pid, etag)
        assert r.status_code == 200, f"write {n} did not change the ETag"
        etag = r.headers["etag"]


def test_one_stores_writes_dont_move_anothers_version(client, two_stores):
    a, b = two_stores
    pid_b = b["store"]["public_id"]
    etag_b = _etag(client, pid_b).headers["etag"]
    h = auth(a["token"])
    item = client.get("/api/menu", headers=h).json()["sections"][0]["items"][0]
    client.patch(f"/api/items/{item['id']}", headers=h, json={"is_sold_out": True})
    assert _etag(client, pid_b, etag_b).status_code == 304


def test_a_no_op_write_does_not_redraw_every_screen(client):
    out = sign_up(client, template="coffee")
    h, pid = auth(out["token"]), out["store"]["public_id"]
    item = client.get("/api/menu", headers=h).json()["sections"][0]["items"][0]
    etag = _etag(client, pid).headers["etag"]
    client.patch(f"/api/items/{item['id']}", headers=h, json={"is_sold_out": False})
    assert _etag(client, pid, etag).status_code == 304
