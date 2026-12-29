"""The private site: SITE_ACCESS_CODE shuts the pages that describe the
product, on the server, and nothing a shop already uses."""
import pytest
from fastapi.testclient import TestClient

from app import main
from app.main import app
from conftest import auth, pair_tv, sign_up

CODE = "test-access-code"
GATED = ("Landing", "ForSquare", "LiveDemo", "Legal")
OPEN = ("index", "SignIn", "SignUp", "Tv", "Embed", "StaffPhone", "AppShell")


@pytest.fixture
def built(tmp_path, monkeypatch):
    """A stand-in for the built web app, with files named as the build names them."""
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>Menu Control</title>")
    for name in GATED + OPEN:
        (tmp_path / "assets" / f"{name}-abc12345.js").write_text(f"// {name}")
    monkeypatch.setattr(main, "STATIC_DIR", str(tmp_path))


def asset(client, name):
    return client.get(f"/assets/{name}-abc12345.js")


def test_the_site_is_public_unless_a_code_is_set(client, built, monkeypatch):
    monkeypatch.delenv("SITE_ACCESS_CODE", raising=False)
    info = client.get("/api/site-info").json()
    assert info["private"] is False and info["locked"] is False
    for name in GATED + OPEN:
        r = asset(client, name)
        assert r.status_code == 200 and "immutable" in r.headers["cache-control"], name
    assert "x-robots-tag" not in client.get("/").headers
    # With no code set there is nothing to open, and nothing to guess at.
    assert client.post("/api/site-access", json={"code": "anything"}).status_code == 200
    assert "set-cookie" not in client.post("/api/site-access", json={"code": "anything"}).headers


def test_a_code_shuts_the_pages_that_describe_the_product(client, built, monkeypatch):
    from app.sample import ensure_sample_store
    monkeypatch.setenv("SAMPLE_MENU_ID", "sampleicecrm")
    ensure_sample_store()
    monkeypatch.setenv("SITE_ACCESS_CODE", CODE)
    info = client.get("/api/site-info").json()
    assert info["private"] is True and info["locked"] is True
    assert info["sample_menu_id"] is None and info["samples"] == []      # not told where the demo is
    for name in GATED:
        r = asset(client, name)
        assert r.status_code == 403 and r.headers["cache-control"] == "no-store", name
        assert name.encode() not in r.content
    # The door itself, and everything a shop uses, still loads.
    for name in OPEN:
        assert asset(client, name).status_code == 200, name
    for path in ("/", "/square", "/login", "/tv", "/m/sampleicecrm"):
        assert client.get(path).status_code == 200, path
    assert client.get("/api/public/menu/sampleicecrm").status_code == 200
    # Search engines are asked to stay out, except from a shop's own menu.
    assert client.get("/").headers["x-robots-tag"] == "noindex, nofollow"
    assert client.get("/square").headers["x-robots-tag"] == "noindex, nofollow"
    assert "x-robots-tag" not in client.get("/m/sampleicecrm").headers
    assert "x-robots-tag" not in client.get("/embed/menu/sampleicecrm").headers


def test_the_code_opens_them_for_that_browser_only(client, built, monkeypatch):
    monkeypatch.setenv("SAMPLE_MENU_ID", "sampleicecrm")
    monkeypatch.setenv("SITE_ACCESS_CODE", CODE)
    wrong = client.post("/api/site-access", json={"code": "not-it"})
    assert wrong.status_code == 403 and "set-cookie" not in wrong.headers
    assert asset(client, "Landing").status_code == 403
    ok = client.post("/api/site-access", json={"code": f"  {CODE} "})      # pasted with spaces
    assert ok.status_code == 200
    cookie = ok.headers["set-cookie"].lower()
    assert "mb_access=" in cookie and "httponly" in cookie and "samesite=lax" in cookie
    assert CODE not in ok.headers["set-cookie"]                             # the cookie isn't the code
    info = client.get("/api/site-info").json()
    assert info["private"] is True and info["locked"] is False and info["sample_menu_id"] == "sampleicecrm"
    for name in GATED:
        r = asset(client, name)
        assert r.status_code == 200 and r.headers["cache-control"] == "private, no-cache", name
    # Another browser is still shut out.
    other = TestClient(app)
    assert asset(other, "Landing").status_code == 403
    assert other.get("/api/site-info").json()["locked"] is True


def test_a_made_up_cookie_opens_nothing(client, built, monkeypatch):
    monkeypatch.setenv("SITE_ACCESS_CODE", CODE)
    for value in ("", "1", CODE, "0" * 64):
        client.cookies.set("mb_access", value)
        assert asset(client, "Landing").status_code == 403, value
        assert client.get("/api/site-info").json()["locked"] is True, value


def test_changing_the_code_shuts_every_browser_again(client, built, monkeypatch):
    monkeypatch.setenv("SITE_ACCESS_CODE", CODE)
    assert client.post("/api/site-access", json={"code": CODE}).status_code == 200
    assert asset(client, "Legal").status_code == 200
    monkeypatch.setenv("SITE_ACCESS_CODE", "a-new-code")
    assert asset(client, "Legal").status_code == 403
    assert client.get("/api/site-info").json()["locked"] is True
    # And unsetting it makes the site public again.
    monkeypatch.delenv("SITE_ACCESS_CODE")
    assert asset(TestClient(app), "Legal").status_code == 200


def test_a_signed_in_shop_needs_no_code(client, built, monkeypatch):
    monkeypatch.setenv("SITE_ACCESS_CODE", CODE)
    owner = sign_up(client)
    assert asset(client, "Legal").status_code == 403                        # signing up alone sets no cookie
    assert client.post("/api/site-access", json={}, headers=auth("not-a-session")).status_code == 403
    assert client.post("/api/site-access", json={}, headers=auth(owner["token"])).status_code == 200
    assert asset(client, "Legal").status_code == 200
    assert client.get("/api/site-info").json()["locked"] is False


def test_guessing_the_code_is_slowed_down(client, built, monkeypatch):
    monkeypatch.setenv("SITE_ACCESS_CODE", CODE)
    for _ in range(10):
        assert client.post("/api/site-access", json={"code": "guess"}).status_code == 403
    r = client.post("/api/site-access", json={"code": CODE})
    assert r.status_code == 429 and "set-cookie" not in r.headers
    assert asset(client, "Landing").status_code == 403


def test_shops_carry_on_while_the_site_is_private(client, built, monkeypatch):
    monkeypatch.setenv("SITE_ACCESS_CODE", CODE)
    owner = sign_up(client)                                                  # an invited shop can still sign up
    assert client.post("/api/login", json={"email": "owner@a.test", "password": "correct horse 1"}).status_code == 200
    menu = client.get("/api/menu", headers=auth(owner["token"]))
    assert menu.status_code == 200
    public_id = menu.json()["store"]["public_id"]
    fresh = TestClient(app)                                                  # a customer, or a screen: no cookie, no session
    assert fresh.get(f"/api/public/menu/{public_id}").status_code == 200
    screen, tv_token = pair_tv(client, owner)
    assert screen["name"] == "Front counter" and tv_token
