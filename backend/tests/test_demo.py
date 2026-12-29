"""A demo site (DEMO_SITE=1, app/demo.py): it shows the software and where
to get it, and takes on no new shops."""
from conftest import auth

PASSWORD = "correct horse 1"


def _signup(client, email="owner@a.test", store_name="Shop A", **extra):
    return client.post("/api/signup", json={"email": email, "password": PASSWORD, "store_name": store_name,
                                            "template": "ice_cream", **extra})


def _login(client, email="owner@a.test"):
    return client.post("/api/login", json={"email": email, "password": PASSWORD})


def test_a_site_is_not_a_demo_unless_switched_on(client, monkeypatch):
    monkeypatch.delenv("DEMO_SITE", raising=False)
    assert client.get("/api/site-info").json()["demo"] is False
    assert _signup(client).status_code == 200
    # Only "1" switches it on, as with ONE_SHOP.
    monkeypatch.setenv("DEMO_SITE", "0")
    assert client.get("/api/site-info").json()["demo"] is False


def test_a_demo_site_says_so_and_takes_no_new_shops(client, monkeypatch):
    monkeypatch.setenv("DEMO_SITE", "1")
    assert client.get("/api/site-info").json()["demo"] is True
    r = _signup(client)
    assert r.status_code == 403 and "demo" in r.json()["detail"]
    assert _login(client).status_code == 401                                   # no account was made


def test_a_sign_up_code_does_not_open_a_demo_site(client, monkeypatch):
    monkeypatch.setenv("DEMO_SITE", "1")
    monkeypatch.setenv("SIGNUP_CODE", "the-code")
    assert _signup(client, signup_code="the-code").status_code == 403
    assert _login(client).status_code == 401


def test_accounts_made_before_still_work_on_a_demo_site(client, monkeypatch):
    monkeypatch.delenv("DEMO_SITE", raising=False)
    owner = _signup(client).json()
    monkeypatch.setenv("DEMO_SITE", "1")
    assert _login(client).status_code == 200
    assert client.get("/api/me", headers=auth(owner["token"])).status_code == 200
    # The owner can still bring their own team in: that is not a new shop.
    token = client.post("/api/team/invites", headers=auth(owner["token"])).json()["token"]
    r = client.post(f"/api/join/{token}", json={"email": "manager@a.test", "password": "manager pass 1"})
    assert r.status_code == 200, r.text


def test_a_shops_own_copy_ignores_the_switch(client, monkeypatch):
    # It has no front page to turn into a demo, and its first visitor has
    # to be able to set it up.
    monkeypatch.setenv("ONE_SHOP", "1")
    monkeypatch.setenv("DEMO_SITE", "1")
    info = client.get("/api/site-info").json()
    assert info["demo"] is False and info["needs_setup"] is True
    assert _signup(client).status_code == 200
