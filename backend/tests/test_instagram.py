"""Posting today's menu to Instagram, against a fake Instagram.

Only the network call (`instagram._http`) is replaced; everything else is
the real code: sign-in, tokens, the picture, the container, publishing.
"""
import base64
import hashlib
import hmac
import io
import json
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from cryptography.fernet import Fernet
from PIL import Image

from conftest import auth, sign_up


class FakeInstagram:
    def __init__(self):
        self.tokens = {"long-1"}
        self.calls = []
        self.containers = {}
        self.published = []
        self.status_after = 1          # status checks before a container is FINISHED
        self.container_status = "FINISHED"
        self.fetched = []
        self.client = None             # to fetch the picture the way Instagram would
        self.permissions = "instagram_business_basic,instagram_business_content_publish"

    def __call__(self, method, url, headers, body):
        u = urlparse(url)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        form = {k: v[0] for k, v in parse_qs(body.decode()).items()} if body else {}
        self.calls.append((method, u.netloc + u.path, {**q, **form}))
        ok = lambda d: (200, json.dumps(d).encode())
        bad_token = (400, json.dumps({"error": {"message": "Invalid OAuth access token.", "code": 190}}).encode())
        if u.path == "/oauth/access_token":
            if form.get("code") != "good-code":
                return 400, json.dumps({"error_message": "Matching code was not found or was already used"}).encode()
            return ok({"data": [{"access_token": "short-1", "user_id": 17841400000000001, "permissions": self.permissions}]})
        if u.path == "/access_token":
            return ok({"access_token": "long-1", "token_type": "bearer", "expires_in": 5183944})
        if u.path == "/refresh_access_token":
            if q.get("access_token") not in self.tokens:
                return bad_token
            self.tokens.add("long-2")
            return ok({"access_token": "long-2", "token_type": "bearer", "expires_in": 5183944})
        if (q.get("access_token") or form.get("access_token")) not in self.tokens:
            return bad_token
        if u.path.endswith("/me"):
            return ok({"user_id": "17841400000000001", "username": "seasidescoops"})
        if u.path.endswith("/media"):
            assert form["media_type"] == "STORIES"
            # Instagram fetches the picture now.
            path = urlparse(form["image_url"]).path
            r = self.client.get(path)
            self.fetched.append((r.status_code, r.headers.get("content-type"), len(r.content)))
            if r.status_code != 200:
                return 400, json.dumps({"error": {"message": "Media download has failed.", "code": 9004}}).encode()
            cid = f"C{len(self.containers) + 1}"
            self.containers[cid] = 0
            return ok({"id": cid})
        if u.path.endswith("/media_publish"):
            self.published.append(form["creation_id"])
            return ok({"id": f"M{len(self.published)}"})
        cid = u.path.rsplit("/", 1)[-1]
        if cid in self.containers:
            self.containers[cid] += 1
            done = self.containers[cid] > self.status_after
            return ok({"status_code": self.container_status if done else "IN_PROGRESS", "id": cid})
        return 404, b"{}"


@pytest.fixture
def fake(monkeypatch, client):
    import app.instagram as ig
    f = FakeInstagram()
    f.client = client
    monkeypatch.setattr(ig, "_http", f)
    monkeypatch.setattr(ig.time, "sleep", lambda s: None)
    monkeypatch.setenv("INSTAGRAM_APP_ID", "ig-app")
    monkeypatch.setenv("INSTAGRAM_APP_SECRET", "ig-secret")
    monkeypatch.setenv("INSTAGRAM_TOKEN_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("PUBLIC_URL", "https://menucontrol.example")
    return f


def _connect(client, h):
    url = client.post("/api/instagram/connect", headers=h).json()["url"]
    q = parse_qs(urlparse(url).query)
    assert q["scope"] == ["instagram_business_basic,instagram_business_content_publish"]
    assert q["redirect_uri"] == ["https://menucontrol.example/api/instagram/callback"]
    return client.get("/api/instagram/callback", params={"state": q["state"][0], "code": "good-code#_"}, follow_redirects=False)


def _story(w=1080, h=1920, fmt="JPEG"):
    out = io.BytesIO()
    Image.new("RGB", (w, h), (250, 240, 230)).save(out, fmt)
    return out.getvalue()


def _post(client, h, data=None):
    return client.post("/api/instagram/stories", headers=h, files={"file": ("story.jpg", data or _story(), "image/jpeg")})


def test_off_without_settings(client):
    h = auth(sign_up(client)["token"])
    assert client.get("/api/instagram", headers=h).json() == {
        "available": False, "redirect_url": "http://testserver/api/instagram/callback", "connected": False}
    assert client.post("/api/instagram/connect", headers=h).status_code == 503
    assert _post(client, h).status_code == 409


def test_connect_and_post_a_story(client, fake):
    owner = sign_up(client)
    h = auth(owner["token"])
    r = _connect(client, h)
    assert r.status_code == 303 and r.headers["location"].endswith("/app/instagram?connected=1")
    st = client.get("/api/instagram", headers=h).json()
    assert st["connected"] and st["username"] == "seasidescoops" and not st["needs_reconnect"]
    # The "#_" Instagram adds to the code is dropped.
    assert next(c for c in fake.calls if c[1].endswith("/oauth/access_token"))[2]["code"] == "good-code"

    r = _post(client, h)
    assert r.status_code == 200, r.text
    post = client.get(f"/api/instagram/stories/{r.json()['id']}", headers=h).json()
    assert post["status"] == "posted", post
    # Instagram fetched a JPEG from the public address; it's gone afterwards.
    assert fake.fetched == [(200, "image/jpeg", fake.fetched[0][2])] and fake.published == ["C1"]
    media = next(c for c in fake.calls if c[1].endswith("/media"))
    assert media[1] == "graph.instagram.com/v27.0/17841400000000001/media"
    assert media[2]["image_url"].startswith("https://menucontrol.example/api/instagram/story-image/")
    assert client.get(urlparse(media[2]["image_url"]).path).status_code == 404
    assert client.get("/api/instagram", headers=h).json()["posts_today"] == 1


def test_the_token_is_stored_encrypted(client, fake):
    h = auth(sign_up(client)["token"])
    _connect(client, h)
    from app.db import SessionLocal
    from app.models import InstagramConnection
    db = SessionLocal()
    conn = db.query(InstagramConnection).one()
    assert "long-1" not in conn.access_token and conn.ig_user_id == "17841400000000001"
    assert conn.token_expires_at > datetime.utcnow() + timedelta(days=59)
    db.close()


def test_the_picture_is_made_safe_and_story_shaped(client, fake):
    h = auth(sign_up(client)["token"])
    _connect(client, h)
    assert _post(client, h, b"not a picture").status_code == 400
    # A PNG of another shape is turned into a 1080x1920 JPEG.
    from app.instagram import clean_story_jpeg
    img = Image.open(io.BytesIO(clean_story_jpeg(_story(800, 800, "PNG"))))
    assert img.format == "JPEG" and img.size == (1080, 1920)


def test_one_at_a_time_and_a_daily_limit(client, fake, monkeypatch):
    import app.instagram as ig
    h = auth(sign_up(client)["token"])
    _connect(client, h)
    monkeypatch.setattr(ig, "DAILY_LIMIT", 2)
    assert _post(client, h).status_code == 200
    assert _post(client, h).status_code == 200
    r = _post(client, h)
    assert r.status_code == 429 and "2 stories" in r.json()["detail"]


def test_instagram_failing_to_finish_is_reported(client, fake):
    h = auth(sign_up(client)["token"])
    _connect(client, h)
    fake.container_status = "ERROR"
    post = client.get(f"/api/instagram/stories/{_post(client, h).json()['id']}", headers=h).json()
    assert post["status"] == "failed" and "couldn't use the picture" in post["error"] and fake.published == []


def test_a_week_old_token_is_renewed_and_a_dead_one_asks_to_reconnect(client, fake):
    h = auth(sign_up(client)["token"])
    _connect(client, h)
    from app.db import SessionLocal
    from app.models import InstagramConnection
    db = SessionLocal()
    db.query(InstagramConnection).update({"token_refreshed_at": datetime.utcnow() - timedelta(days=8)})
    db.commit()
    assert client.get(f"/api/instagram/stories/{_post(client, h).json()['id']}", headers=h).json()["status"] == "posted"
    assert any(c[1].endswith("/refresh_access_token") for c in fake.calls)
    # The user took the app away in Instagram: the token stops working.
    fake.tokens.clear()
    post = client.get(f"/api/instagram/stories/{_post(client, h).json()['id']}", headers=h).json()
    assert post["status"] == "failed"
    st = client.get("/api/instagram", headers=h).json()
    assert st["needs_reconnect"] is True
    assert _post(client, h).status_code == 409
    db.close()


def test_declined_or_without_posting_permission(client, fake):
    h = auth(sign_up(client)["token"])
    url = client.post("/api/instagram/connect", headers=h).json()["url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    r = client.get("/api/instagram/callback", params={"state": state, "error": "access_denied"}, follow_redirects=False)
    assert r.headers["location"].endswith("?error=declined")
    r = client.get("/api/instagram/callback", params={"state": state, "code": "good-code"}, follow_redirects=False)
    assert r.headers["location"].endswith("?error=expired")              # a state works once
    fake.permissions = "instagram_business_basic"
    assert _connect(client, h).headers["location"].endswith("?error=publish")
    assert client.get("/api/instagram", headers=h).json()["connected"] is False


def test_only_the_owner_connects_and_shops_stay_apart(client, fake):
    a = auth(sign_up(client, "a@a.test", "Shop A")["token"])
    b = auth(sign_up(client, "b@b.test", "Shop B")["token"])
    _connect(client, a)
    assert client.get("/api/instagram", headers=b).json()["connected"] is False
    pid = _post(client, a).json()["id"]
    assert client.get(f"/api/instagram/stories/{pid}", headers=b).status_code == 404
    assert _post(client, b).status_code == 409
    assert client.delete("/api/instagram", headers=b).status_code == 404
    assert client.get("/api/instagram", headers=a).json()["connected"] is True


def _signed(payload, secret="ig-secret"):
    p = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    sig = base64.urlsafe_b64encode(hmac.new(secret.encode(), p.encode(), hashlib.sha256).digest()).decode().rstrip("=")
    return f"{sig}.{p}"


def test_deauthorize_and_data_deletion_callbacks(client, fake):
    h = auth(sign_up(client)["token"])
    _connect(client, h)
    bad = client.post("/api/instagram/deauthorize", data={"signed_request": _signed({"user_id": "17841400000000001"}, "wrong")})
    assert bad.status_code == 400 and client.get("/api/instagram", headers=h).json()["connected"] is True
    r = client.post("/api/instagram/deauthorize", data={"signed_request": _signed({"user_id": "17841400000000001"})})
    assert r.status_code == 200 and client.get("/api/instagram", headers=h).json()["connected"] is False
    _connect(client, h)
    r = client.post("/api/instagram/data-deletion", data={"signed_request": _signed({"user_id": "17841400000000001"})})
    assert r.status_code == 200 and r.json()["confirmation_code"] and r.json()["url"].startswith("https://menucontrol.example/")
    assert client.get("/api/instagram", headers=h).json()["connected"] is False


def test_disconnect(client, fake):
    h = auth(sign_up(client)["token"])
    _connect(client, h)
    assert client.delete("/api/instagram", headers=h).json() == {"connected": False}
    assert _post(client, h).status_code == 409
