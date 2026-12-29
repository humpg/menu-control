import os
from datetime import datetime, timedelta

import pytest

from conftest import auth, pair_tv, png_bytes, sign_up


@pytest.fixture
def outbox(monkeypatch):
    """Email turned on, with the network call replaced: what would have
    been sent lands here. The code under test (the routes and mailer.send)
    runs for real."""
    sent = []
    import app.mailer as mailer
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")
    monkeypatch.setenv("EMAIL_FROM", "Menu Control <hello@example.test>")
    monkeypatch.setenv("PUBLIC_URL", "https://menuboard.example")
    monkeypatch.delenv("MAIL_LOG", raising=False)
    monkeypatch.setattr(mailer, "_post", lambda payload, key: sent.append((payload, key)) or 200)
    return sent


def _link_token(outbox):
    payload, key = outbox[-1]
    text = payload["text"]
    assert "https://menuboard.example/reset-password?token=" in text
    return text.split("token=")[1].split()[0]


def test_reset_flow_end_to_end(client, outbox):
    owner = sign_up(client, email="o@x.test", password="old password 1")
    assert client.post("/api/password/forgot", json={"email": " O@X.test "}).json() == {"ok": True}
    payload, key = outbox[-1]
    assert payload["to"] == ["o@x.test"] and key == "re_test_key" and "Reset" in payload["subject"]
    token = _link_token(outbox)

    assert client.post("/api/password/reset", json={"token": token, "password": "new password 2"}).status_code == 200
    # Signed out everywhere; old password dead, new one works; link single-use.
    assert client.get("/api/me", headers=auth(owner["token"])).status_code == 401
    assert client.post("/api/login", json={"email": "o@x.test", "password": "old password 1"}).status_code == 401
    assert client.post("/api/login", json={"email": "o@x.test", "password": "new password 2"}).status_code == 200
    assert client.post("/api/password/reset", json={"token": token, "password": "third password 3"}).status_code == 400


def test_forgot_says_the_same_for_unknown_emails_and_sends_nothing(client, outbox):
    sign_up(client, email="o@x.test")
    r = client.post("/api/password/forgot", json={"email": "nobody@x.test"})
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert outbox == []


def test_reset_link_expires(client, outbox):
    from app.db import SessionLocal
    from app.models import PasswordReset
    sign_up(client, email="o@x.test")
    client.post("/api/password/forgot", json={"email": "o@x.test"})
    token = _link_token(outbox)
    db = SessionLocal()
    db.query(PasswordReset).one().expires_at = datetime.utcnow() - timedelta(seconds=1)
    db.commit()
    db.close()
    assert client.post("/api/password/reset", json={"token": token, "password": "new password 2"}).status_code == 400


def test_only_a_hash_of_the_reset_token_is_stored(client, outbox):
    from app.db import SessionLocal
    from app.models import PasswordReset
    sign_up(client, email="o@x.test")
    client.post("/api/password/forgot", json={"email": "o@x.test"})
    token = _link_token(outbox)
    db = SessionLocal()
    assert db.query(PasswordReset).one().token_hash != token
    db.close()


def test_a_newer_reset_cancels_older_links(client, outbox):
    sign_up(client, email="o@x.test")
    client.post("/api/password/forgot", json={"email": "o@x.test"})
    first = _link_token(outbox)
    client.post("/api/password/forgot", json={"email": "o@x.test"})
    second = _link_token(outbox)
    assert client.post("/api/password/reset", json={"token": second, "password": "new password 2"}).status_code == 200
    assert client.post("/api/password/reset", json={"token": first, "password": "other password 3"}).status_code == 400


def test_forgot_is_rate_limited(client, outbox):
    sign_up(client, email="o@x.test")
    codes = [client.post("/api/password/forgot", json={"email": "o@x.test"}).status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]


def test_without_an_email_provider_it_says_so(client, monkeypatch):
    for k in ("RESEND_API_KEY", "EMAIL_FROM", "MAIL_LOG"):
        monkeypatch.delenv(k, raising=False)
    sign_up(client, email="o@x.test")
    assert client.get("/api/password/email-available").json() == {"available": False}
    assert client.post("/api/password/forgot", json={"email": "o@x.test"}).status_code == 503


def test_a_provider_failure_does_not_break_the_page(client, outbox, monkeypatch):
    import urllib.error
    import app.mailer as mailer
    def boom(payload, key):
        raise urllib.error.URLError("down")
    monkeypatch.setattr(mailer, "_post", boom)
    sign_up(client, email="o@x.test")
    assert client.post("/api/password/forgot", json={"email": "o@x.test"}).status_code == 200


def test_export_has_the_menu_and_no_secrets(client):
    owner = sign_up(client, template="coffee")
    h = auth(owner["token"])
    pair_tv(client, owner)
    client.post("/api/staff-link", headers=h, json={"pin": "2468"})
    data = client.get("/api/account/export", headers=h).json()
    assert data["account"]["email"] == "owner@a.test"
    assert [s["name"] for s in data["menu"]][:2] == ["Today's Specials", "Espresso"]
    assert data["screens"][0]["name"] == "Front counter"
    raw = str(data)
    for secret in ("token", "pin_hash", "password_hash", owner["token"], owner["store"]["public_id"]):
        assert secret not in raw, secret


def test_delete_account_removes_everything_including_pictures(client, two_stores):
    from app.db import SessionLocal
    from app.media import media_path
    from app.models import AuthSession, Item, Screen, Section, StaffLink, Store, Upload, User
    a, b = two_stores
    h = auth(a["token"])
    screen, tv_token = pair_tv(client, a)
    up = client.post("/api/uploads", headers=h, files={"file": ("p.png", png_bytes(), "image/png")}).json()
    client.post(f"/api/screens/{screen['id']}/slides", headers=h, json={"kind": "image", "upload_id": up["id"]})
    client.post("/api/staff-link", headers=h, json={"pin": "2468"})
    filename = up["url"].rsplit("/", 1)[1]
    assert os.path.exists(media_path(filename))

    body = {"password": "correct horse 1", "store_name": "Shop A"}
    assert client.request("DELETE", "/api/account", headers=h, json={**body, "password": "wrong one"}).status_code == 403
    assert client.request("DELETE", "/api/account", headers=h, json={**body, "store_name": "shop a"}).status_code == 400
    assert client.request("DELETE", "/api/account", headers=h, json=body).status_code == 200

    assert not os.path.exists(media_path(filename))
    assert client.get(f"/api/tv/screen/{tv_token}").status_code == 404
    assert client.get(f"/api/public/menu/{a['store']['public_id']}").status_code == 404
    assert client.get("/api/me", headers=h).status_code == 401
    db = SessionLocal()
    for model in (User, AuthSession, Section, Item, Screen, Upload, StaffLink):
        rows = db.query(model).all()
        assert all(getattr(r, "store_id", None) != 1 for r in rows if hasattr(r, "store_id")), model
    assert db.query(Store).count() == 1 and db.query(User).count() == 1    # shop B untouched
    db.close()
    assert client.get("/api/menu", headers=auth(b["token"])).status_code == 200
