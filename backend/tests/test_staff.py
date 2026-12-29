from conftest import auth, sign_up


def _link(client, owner, pin="2468"):
    r = client.post("/api/staff-link", headers=auth(owner["token"]), json={"pin": pin})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def _unlock(client, link, pin="2468"):
    return client.post(f"/api/staff/{link}/unlock", json={"pin": pin})


def _staff(client, owner, pin="2468"):
    link = _link(client, owner, pin)
    r = _unlock(client, link, pin)
    assert r.status_code == 200, r.text
    return link, auth(r.json()["token"])


def test_staff_can_flip_sold_out_and_featured(client):
    owner = sign_up(client, template="coffee", store_name="Bean There")
    link, h = _staff(client, owner)
    assert client.get(f"/api/staff/{link}").json() == {"store_name": "Bean There"}
    menu = client.get("/api/staff-menu", headers=h).json()
    item = menu["sections"][1]["items"][0]                             # Espresso
    assert set(item) == {"id", "name", "is_sold_out", "is_featured", "is_hidden", "is_coming_soon", "status",
                         "square_sold_out"}   # no prices, no settings
    r = client.patch(f"/api/staff-items/{item['id']}", headers=h, json={"is_sold_out": True, "is_featured": True})
    assert r.json() == {"id": item["id"], "is_sold_out": True, "is_featured": True, "is_coming_soon": False,
                        "is_hidden": False, "status": "sold_out"}
    owner_view = client.get("/api/menu", headers=auth(owner["token"])).json()["sections"][1]["items"][0]
    assert owner_view["is_sold_out"] and owner_view["is_featured"]


def test_staff_cannot_change_anything_else(client):
    owner = sign_up(client, template="coffee")
    link, h = _staff(client, owner)
    item = client.get("/api/staff-menu", headers=h).json()["sections"][0]["items"][0]
    for bad in ({"name": "Hacked"}, {"prices": [{"label": "", "amount": 0}]}, {"is_hidden": True},
                {"is_sold_out": True, "description": "x"}):
        assert client.patch(f"/api/staff-items/{item['id']}", headers=h, json=bad).status_code == 422, bad
    after = client.get("/api/menu", headers=auth(owner["token"])).json()["sections"][0]["items"][0]
    assert after["name"] == item["name"] and not after["is_hidden"] and not after["is_sold_out"]


def test_a_staff_token_never_opens_owner_routes(client):
    owner = sign_up(client)
    _, h = _staff(client, owner)
    for method, path in (("get", "/api/menu"), ("get", "/api/me"), ("patch", "/api/store"), ("get", "/api/screens"),
                         ("get", "/api/staff-link"), ("post", "/api/staff-link"), ("put", "/api/store/theme")):
        kwargs = {"headers": h}
        if method in ("patch", "post", "put"):
            kwargs["json"] = {}
        assert getattr(client, method)(path, **kwargs).status_code == 401, path


def test_an_owner_token_is_not_a_staff_token(client):
    owner = sign_up(client)
    _link(client, owner)
    assert client.get("/api/staff-menu", headers=auth(owner["token"])).status_code == 401


def test_wrong_pin_and_rate_limit(client):
    owner = sign_up(client)
    link = _link(client, owner, "2468")
    codes = [_unlock(client, link, f"{1000 + n}").status_code for n in range(11)]
    assert codes[:10] == [401] * 10 and codes[10] == 429
    assert _unlock(client, link, "2468").status_code == 429     # even the right one, until it cools off


def test_pin_rules(client):
    owner = sign_up(client)
    for bad in ("123", "123456789", "12a4", ""):
        assert client.post("/api/staff-link", headers=auth(owner["token"]), json={"pin": bad}).status_code == 422, bad


def test_new_link_or_turning_off_signs_every_phone_out(client):
    owner = sign_up(client)
    old_link, h = _staff(client, owner)
    new_link = _link(client, owner, "1357")
    assert new_link != old_link
    assert client.get("/api/staff-menu", headers=h).status_code == 401
    assert _unlock(client, old_link, "2468").status_code == 404
    assert _unlock(client, new_link, "2468").status_code == 401
    r = _unlock(client, new_link, "1357")
    h2 = auth(r.json()["token"])
    assert client.get("/api/staff-menu", headers=h2).status_code == 200
    client.delete("/api/staff-link", headers=auth(owner["token"]))
    assert client.get("/api/staff-menu", headers=h2).status_code == 401
    assert client.get(f"/api/staff/{new_link}").status_code == 404


def test_staff_session_expires(client):
    from datetime import datetime, timedelta
    from app.db import SessionLocal
    from app.models import StaffSession
    owner = sign_up(client)
    _, h = _staff(client, owner)
    db = SessionLocal()
    s = db.query(StaffSession).one()
    s.expires_at = datetime.utcnow() - timedelta(seconds=1)
    db.commit()
    db.close()
    assert client.get("/api/staff-menu", headers=h).status_code == 401


def test_staff_of_one_store_cannot_touch_another(client, two_stores):
    a, b = two_stores
    _, h = _staff(client, a)
    b_item = client.get("/api/menu", headers=auth(b["token"])).json()["sections"][0]["items"][0]
    assert client.patch(f"/api/staff-items/{b_item['id']}", headers=h, json={"is_sold_out": True}).status_code == 404
    assert client.get("/api/menu", headers=auth(b["token"])).json()["sections"][0]["items"][0]["is_sold_out"] is False


def test_staff_changes_reach_screens(client):
    owner = sign_up(client)
    pid = owner["store"]["public_id"]
    tag = client.get(f"/api/public/menu/{pid}").headers["etag"]
    _, h = _staff(client, owner)
    item = client.get("/api/staff-menu", headers=h).json()["sections"][0]["items"][0]
    client.patch(f"/api/staff-items/{item['id']}", headers=h, json={"is_sold_out": True})
    assert client.get(f"/api/public/menu/{pid}", headers={"If-None-Match": tag}).status_code == 200


def test_staff_link_status_for_the_owner(client):
    owner = sign_up(client)
    h = auth(owner["token"])
    assert client.get("/api/staff-link", headers=h).json() == {"enabled": False}
    link, _ = _staff(client, owner)
    info = client.get("/api/staff-link", headers=h).json()
    assert info["enabled"] and info["token"] == link and info["phones"] == 1
    assert "pin" not in info and "pin_hash" not in info


def test_unlock_until_pin_changes_by_default(client):
    from datetime import datetime, timedelta
    from app.db import SessionLocal
    from app.models import StaffSession
    owner = sign_up(client)
    link, h = _staff(client, owner)
    assert client.get("/api/staff-link", headers=auth(owner["token"])).json()["unlock"] == "pin"
    db = SessionLocal()
    s = db.query(StaffSession).one()
    assert s.expires_at - datetime.utcnow() > timedelta(days=365)
    db.close()
    # Still in, but only until the PIN changes.
    _link(client, owner, "1357")
    assert client.get("/api/staff-menu", headers=h).status_code == 401


def test_shortening_unlock_applies_to_phones_already_in(client):
    from datetime import datetime, timedelta
    from app.db import SessionLocal
    from app.models import StaffSession
    owner = sign_up(client)
    ho = auth(owner["token"])
    _, h = _staff(client, owner)
    db = SessionLocal()
    s = db.query(StaffSession).one()
    s.created_at = datetime.utcnow() - timedelta(hours=13)          # unlocked yesterday
    db.commit()
    db.close()
    assert client.get("/api/staff-menu", headers=h).status_code == 200
    assert client.put("/api/staff-link/unlock", headers=ho, json={"unlock": "12h"}).json() == {"unlock": "12h"}
    assert client.get("/api/staff-menu", headers=h).status_code == 401
    assert client.put("/api/staff-link/unlock", headers=ho, json={"unlock": "forever"}).status_code == 422
