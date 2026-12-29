"""Adding items from a staff phone: off until the owner turns it on."""
from conftest import auth, sign_up


def _staff(client, owner, pin="2468"):
    ho = auth(owner["token"])
    link = client.post("/api/staff-link", headers=ho, json={"pin": pin}).json()["token"]
    return auth(client.post(f"/api/staff/{link}/unlock", json={"pin": pin}).json()["token"])


def _first_section(client, h):
    return client.get("/api/staff-menu", headers=h).json()["sections"][0]


def test_off_until_the_owner_turns_it_on(client):
    owner = sign_up(client, template="coffee")
    ho = auth(owner["token"])
    h = _staff(client, owner)
    menu = client.get("/api/staff-menu", headers=h).json()
    assert menu["store"]["can_add"] is False and client.get("/api/staff-link", headers=ho).json()["can_add"] is False
    sec = menu["sections"][0]
    assert client.post("/api/staff-items", headers=h, json={"section_id": sec["id"], "name": "Gingerbread Latte"}).status_code == 403
    assert client.put("/api/staff-link/adding", headers=ho, json={"can_add": True}).json() == {"can_add": True}
    assert client.get("/api/staff-menu", headers=h).json()["store"]["can_add"] is True
    r = client.post("/api/staff-items", headers=h, json={"section_id": sec["id"], "name": " Gingerbread Latte ", "price": 5.75,
                                                       "allergens": ["milk"], "is_featured": True, "status": "coming_soon"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "coming_soon" and r.json()["name"] == "Gingerbread Latte"
    owner_item = next(i for s in client.get("/api/menu", headers=ho).json()["sections"] for i in s["items"] if i["name"] == "Gingerbread Latte")
    assert owner_item["prices"] == [{"label": "", "amount": 5.75}] and owner_item["allergens"] == ["milk"] and owner_item["is_featured"]
    assert owner_item["section_id"] == sec["id"] and owner_item["position"] == len(sec["items"])   # added at the end
    pub = client.get(f"/api/public/menu/{owner['store']['public_id']}").json()
    assert any(i["name"] == "Gingerbread Latte" and i["is_coming_soon"] for s in pub["sections"] for i in s["items"])


def test_a_staff_phone_adds_only_what_it_may(client):
    owner = sign_up(client, template="coffee")
    client.put("/api/staff-link/adding", headers=auth(owner["token"]), json={"can_add": True})
    h = _staff(client, owner)
    sid = _first_section(client, h)["id"]
    for bad in ({"section_id": sid, "name": "x", "description": "sneaky"},
                {"section_id": sid, "name": "x", "prices": [{"label": "", "amount": 1}]},
                {"section_id": sid, "name": "x", "status": "hidden"},
                {"section_id": sid, "name": "x", "allergens": ["glitter"]},
                {"section_id": sid, "name": ""},
                {"section_id": sid, "name": "x", "price": -1}):
        assert client.post("/api/staff-items", headers=h, json=bad).status_code == 422, bad


def test_cannot_add_into_another_shop(client, two_stores):
    a, b = two_stores
    client.put("/api/staff-link/adding", headers=auth(a["token"]), json={"can_add": True})
    h = _staff(client, a)
    other = client.get("/api/menu", headers=auth(b["token"])).json()["sections"][0]["id"]
    assert client.post("/api/staff-items", headers=h, json={"section_id": other, "name": "Hijack"}).status_code == 404
    assert not any(i["name"] == "Hijack" for s in client.get("/api/menu", headers=auth(b["token"])).json()["sections"] for i in s["items"])


def test_owner_routes_need_an_owner(client):
    owner = sign_up(client)
    h = _staff(client, owner)
    assert client.put("/api/staff-link/adding", headers=h, json={"can_add": True}).status_code == 401
    assert client.post("/api/staff-items", json={"section_id": 1, "name": "x"}).status_code == 401
