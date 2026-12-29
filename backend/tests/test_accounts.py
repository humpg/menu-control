from conftest import auth, sign_up


def test_sign_up_builds_the_store_from_its_template(client):
    out = sign_up(client, template="coffee", store_name="  Bean There  ")
    assert out["store"]["name"] == "Bean There"
    menu = client.get("/api/menu", headers=auth(out["token"])).json()
    names = [s["name"] for s in menu["sections"]]
    assert names[:3] == ["Today's Specials", "Espresso", "Brewed"]
    latte = next(i for s in menu["sections"] for i in s["items"] if i["name"] == "Latte")
    assert latte["prices"] == [{"label": "12 oz", "amount": 5.0}, {"label": "16 oz", "amount": 5.75}]
    assert menu["store"]["theme"]["heading_font"] == "playfair"


def test_every_template_loads(client):
    keys = [t["key"] for t in client.get("/api/templates").json()]
    assert keys == ["ice_cream", "coffee", "bakery", "cheesesteak", "blank"]
    for i, key in enumerate(keys):
        sign_up(client, email=f"t{i}@x.test", template=key)


def test_duplicate_email_is_refused_whatever_its_case(client):
    sign_up(client, email="Same@Shop.test")
    r = client.post("/api/signup", json={"email": "same@shop.TEST", "password": "x" * 12,
                                         "store_name": "Two", "template": "blank"})
    assert r.status_code == 409


def test_sign_up_validation(client):
    base = {"email": "a@b.test", "password": "long enough pw", "store_name": "S", "template": "blank"}
    for bad in ({"email": "not-an-email"}, {"password": "short"}, {"store_name": "   "}, {"template": "nope"}):
        assert client.post("/api/signup", json={**base, **bad}).status_code == 422, bad


def test_password_is_not_stored_in_the_clear(client):
    from app.db import SessionLocal
    from app.models import AuthSession, User
    out = sign_up(client, password="correct horse 1")
    db = SessionLocal()
    u = db.query(User).one()
    assert "correct horse" not in u.password_hash and u.password_hash.startswith("scrypt$")
    assert db.query(AuthSession).one().token_hash != out["token"]
    db.close()


def test_login_and_logout(client):
    sign_up(client, email="o@x.test", password="correct horse 1")
    assert client.post("/api/login", json={"email": "o@x.test", "password": "wrong password"}).status_code == 401
    assert client.post("/api/login", json={"email": "nobody@x.test", "password": "correct horse 1"}).status_code == 401
    r = client.post("/api/login", json={"email": " O@X.test ", "password": "correct horse 1"})
    assert r.status_code == 200
    token = r.json()["token"]
    assert client.get("/api/me", headers=auth(token)).status_code == 200
    client.post("/api/logout", headers=auth(token))
    assert client.get("/api/me", headers=auth(token)).status_code == 401


def test_owner_routes_need_a_session(client):
    for method, path in (("get", "/api/menu"), ("get", "/api/me"), ("post", "/api/sections"),
                         ("patch", "/api/items/1"), ("patch", "/api/store")):
        assert getattr(client, method)(path, headers={"Authorization": "Bearer nonsense"}).status_code == 401
        assert getattr(client, method)(path).status_code == 401


def test_expired_session_is_refused(client):
    from datetime import datetime, timedelta
    from app.db import SessionLocal
    from app.models import AuthSession
    token = sign_up(client)["token"]
    db = SessionLocal()
    s = db.query(AuthSession).one()
    s.expires_at = datetime.utcnow() - timedelta(seconds=1)
    db.commit()
    db.close()
    assert client.get("/api/me", headers=auth(token)).status_code == 401


def test_login_is_rate_limited_per_account(client):
    sign_up(client, email="o@x.test", password="correct horse 1")
    codes = [client.post("/api/login", json={"email": "o@x.test", "password": f"guess {n}"}).status_code
             for n in range(11)]
    assert codes[:10] == [401] * 10 and codes[10] == 429
    # Even the right password waits it out.
    assert client.post("/api/login", json={"email": "o@x.test", "password": "correct horse 1"}).status_code == 429


def test_sign_up_is_rate_limited(client):
    codes = [client.post("/api/signup", json={"email": f"s{n}@x.test", "password": "long enough pw",
                                              "store_name": "S", "template": "blank"}).status_code
             for n in range(6)]
    assert codes == [200] * 5 + [429]


def test_signup_code_gate(client, monkeypatch):
    monkeypatch.setenv("SIGNUP_CODE", "first-shops")
    assert client.get("/api/site-info").json()["signup_code_required"] is True
    base = {"email": "a@b.test", "password": "long enough pw", "store_name": "S", "template": "blank"}
    assert client.post("/api/signup", json=base).status_code == 403
    assert client.post("/api/signup", json={**base, "signup_code": "wrong"}).status_code == 403
    assert client.post("/api/signup", json={**base, "signup_code": " first-shops "}).status_code == 200
    monkeypatch.delenv("SIGNUP_CODE")
    assert client.post("/api/signup", json={**base, "email": "c@d.test"}).status_code == 200


def test_site_info_says_whether_square_is_switched_on(client, monkeypatch):
    keys = ("SQUARE_APPLICATION_ID", "SQUARE_APPLICATION_SECRET", "SQUARE_TOKEN_KEY")
    for key in keys:
        monkeypatch.delenv(key, raising=False)
    assert client.get("/api/site-info").json()["square_available"] is False
    for key in keys:
        monkeypatch.setenv(key, "x")
    assert client.get("/api/site-info").json()["square_available"] is True


def test_sample_store_is_made_once_and_has_no_owner(client, monkeypatch):
    from app.db import SessionLocal
    from app.models import Store, User
    from app.sample import ensure_sample_store
    monkeypatch.setenv("SAMPLE_MENU_ID", "samplesample")
    ensure_sample_store()
    ensure_sample_store()
    db = SessionLocal()
    stores = db.query(Store).filter(Store.public_id == "samplesample").all()
    assert len(stores) == 1 and db.query(User).filter(User.store_id == stores[0].id).count() == 0
    db.close()
    menu = client.get("/api/public/menu/samplesample").json()
    assert menu["store"]["name"] == "Seaside Scoops"
    assert any(i["is_sold_out"] for s in menu["sections"] for i in s["items"])
    assert client.get("/api/site-info").json()["sample_menu_id"] == "samplesample"


def test_two_sample_shops(client, monkeypatch):
    from app.sample import ensure_sample_store
    monkeypatch.setenv("SAMPLE_MENU_ID", "sampleicecrm")
    # A retired key (cheesesteak) and nonsense are ignored.
    monkeypatch.setenv("SAMPLE_MENUS", "cafe=samplecafe01, cheesesteak=samplesteak1, nonsense=x")
    ensure_sample_store()
    info = client.get("/api/site-info").json()
    assert [(s["key"], s["menu_id"]) for s in info["samples"]] == [("ice_cream", "sampleicecrm"), ("cafe", "samplecafe01")]
    assert client.get("/api/public/menu/samplesteak1").status_code == 404
    cafe = client.get("/api/public/menu/samplecafe01").json()
    assert cafe["store"]["name"] == "Lantern Coffee House" and cafe["store"]["theme"]["heading_font"] == "playfair"
    assert [s["name"] for s in cafe["sections"]] == ["Today's Specials", "Espresso Bar"]
    assert [i["name"] for i in cafe["sections"][1]["items"]] == ["Cappuccino", "Latte", "Americano"]
    sold = [i["name"] for s in cafe["sections"] for i in s["items"] if i["is_sold_out"]]
    assert sold == ["Maple Oat Latte"]
    scoops = client.get("/api/public/menu/sampleicecrm").json()
    assert [s["name"] for s in scoops["sections"]] == ["Today's Features", "Flavors", "Cups & Cones"]
    assert [i["name"] for i in scoops["sections"][2]["items"]] == ["Single", "Double", "Triple"]
