"""One shop on its own computer (ONE_SHOP=1, app/oneshop.py): the first
visitor sets the shop up, and after that sign-up is shut."""
from app import resetlink
from app.db import SessionLocal
from conftest import auth, pair_tv, sign_up


def _signup(client, email="owner@a.test", store_name="Shop A", **extra):
    return client.post("/api/signup", json={"email": email, "password": "correct horse 1", "store_name": store_name,
                                            "template": "ice_cream", **extra})


def test_the_hosted_site_is_unchanged(client, monkeypatch):
    monkeypatch.delenv("ONE_SHOP", raising=False)
    info = client.get("/api/site-info").json()
    assert info["one_shop"] is False and info["needs_setup"] is False
    assert _signup(client, "a@a.test").status_code == 200
    assert _signup(client, "b@b.test", "Shop B").status_code == 200           # any number of shops


def test_the_first_visitor_sets_the_shop_up(client, monkeypatch):
    monkeypatch.setenv("ONE_SHOP", "1")
    monkeypatch.setenv("SIGNUP_CODE", "left-over-code")                        # ignored: there is nobody to invite yet
    info = client.get("/api/site-info").json()
    assert info["one_shop"] is True and info["needs_setup"] is True and info["signup_code_required"] is False
    r = _signup(client, store_name="Corner Creamery")
    assert r.status_code == 200, r.text
    owner = r.json()
    assert owner["store"]["name"] == "Corner Creamery" and owner["user"]["role"] == "owner"
    assert client.get("/api/site-info").json()["needs_setup"] is False


def test_after_setup_nobody_else_can_sign_up(client, monkeypatch):
    monkeypatch.setenv("ONE_SHOP", "1")
    assert _signup(client).status_code == 200
    again = _signup(client, "second@b.test", "Shop B")
    assert again.status_code == 403 and "already set up" in again.json()["detail"]
    # Not even with the same details, and no second shop was made.
    assert _signup(client).status_code == 403
    assert client.post("/api/login", json={"email": "second@b.test", "password": "correct horse 1"}).status_code == 401


def test_the_team_still_joins_by_invitation(client, monkeypatch):
    monkeypatch.setenv("ONE_SHOP", "1")
    owner = _signup(client).json()
    token = client.post("/api/team/invites", headers=auth(owner["token"])).json()["token"]
    r = client.post(f"/api/join/{token}", json={"email": "manager@a.test", "password": "manager pass 1"})
    assert r.status_code == 200, r.text
    me = client.get("/api/me", headers=auth(r.json()["token"])).json()
    assert me["user"]["role"] == "manager" and me["store"]["public_id"] == owner["store"]["public_id"]


def test_everything_is_included_and_screens_pair(client, monkeypatch):
    monkeypatch.setenv("ONE_SHOP", "1")
    for key in ("STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET", "STRIPE_PRICE_ID"):
        monkeypatch.delenv(key, raising=False)
    owner = _signup(client).json()
    plan = client.get("/api/billing", headers=auth(owner["token"])).json()
    assert plan["plan"] == "pro" and plan["why"] == "billing_off"
    # More screens than the hosted Free plan allows.
    for n in range(3):
        screen, tv_token = pair_tv(client, owner, name=f"Screen {n + 1}")
        assert tv_token


def test_a_screen_shows_no_qr_code(client, monkeypatch):
    """The menu page can't be reached from outside the shop, so a QR code
    would lead a customer's phone nowhere, even with an address set."""
    monkeypatch.setenv("ONE_SHOP", "1")
    monkeypatch.setenv("PUBLIC_URL", "http://menuboard.local")
    owner = _signup(client).json()
    screen, tv = pair_tv(client, owner)
    r = client.patch(f"/api/screens/{screen['id']}", headers=auth(owner["token"]), json={"show_qr": True})
    assert r.status_code == 200
    assert "qr_url" not in client.get(f"/api/tv/screen/{tv}").json()


def test_a_reset_link_made_on_the_device(client, monkeypatch):
    monkeypatch.setenv("ONE_SHOP", "1")
    _signup(client)
    db = SessionLocal()
    try:
        assert resetlink.make(db, "nobody@a.test", "http://menuboard.local") is None
        link = resetlink.make(db, "  OWNER@a.test ", "http://menuboard.local/")
    finally:
        db.close()
    assert link.startswith("http://menuboard.local/reset-password?token=")
    token = link.split("token=")[1]
    assert client.post("/api/password/reset", json={"token": token, "password": "a brand new one 2"}).status_code == 200
    assert client.post("/api/login", json={"email": "owner@a.test", "password": "a brand new one 2"}).status_code == 200
    assert client.post("/api/login", json={"email": "owner@a.test", "password": "correct horse 1"}).status_code == 401
    # Once only.
    assert client.post("/api/password/reset", json={"token": token, "password": "and another one 3"}).status_code == 400


def test_the_reset_command_lists_accounts_when_the_email_is_wrong(client, monkeypatch, capsys):
    monkeypatch.setenv("ONE_SHOP", "1")
    monkeypatch.setenv("PUBLIC_URL", "http://menuboard.local")
    _signup(client)
    assert resetlink.main(["resetlink"]) == 2
    assert resetlink.main(["resetlink", "typo@a.test"]) == 1
    assert "owner@a.test" in capsys.readouterr().out
    assert resetlink.main(["resetlink", "owner@a.test"]) == 0
    out = capsys.readouterr().out
    assert "http://menuboard.local/reset-password?token=" in out and "localhost" not in out
