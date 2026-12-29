"""Item photos (including from Square), video slides, slide styles, and a
second menu language."""
import io

import pytest

from conftest import auth, pair_tv, png_bytes, sign_up

MP4 = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2" + b"\x00" * 2000


def _menu(client, h):
    return client.get("/api/menu", headers=h).json()["sections"]


def _item(sections, name):
    return next(i for s in sections for i in s["items"] if i["name"] == name)


def _photo(client, h, color=(200, 30, 30)):
    r = client.post("/api/uploads", headers=h, files={"file": ("p.png", png_bytes(color=color), "image/png")})
    assert r.status_code == 200, r.text
    return r.json()


def _video(client, h, raw=MP4):
    return client.post("/api/uploads/video?width=1920&height=1080", headers=h, files={"file": ("v.mp4", raw, "video/mp4")})


# ── Item photos ─────────────────────────────────────────────────────────

def test_an_item_photo_shows_on_the_menus_and_protects_the_upload(client):
    owner = sign_up(client, template="coffee")
    h = auth(owner["token"])
    latte = _item(_menu(client, h), "Latte")
    up = _photo(client, h)
    r = client.patch(f"/api/items/{latte['id']}", headers=h, json={"photo_upload_id": up["id"]})
    assert r.json()["photo"] == up["url"]
    pub = client.get(f"/api/public/menu/{owner['store']['public_id']}").json()
    assert _item(pub["sections"], "Latte")["photo"] == up["url"]
    assert client.delete(f"/api/uploads/{up['id']}", headers=h).status_code == 400       # still in use
    assert client.patch(f"/api/items/{latte['id']}", headers=h, json={"photo_upload_id": None}).json()["photo"] is None
    assert client.delete(f"/api/uploads/{up['id']}", headers=h).status_code == 200


def test_a_photo_must_be_this_shops_and_a_picture(client, two_stores):
    a, b = two_stores
    ha, hb = auth(a["token"]), auth(b["token"])
    theirs = _photo(client, hb)
    mine = _item(_menu(client, ha), "Vanilla Bean")
    assert client.patch(f"/api/items/{mine['id']}", headers=ha, json={"photo_upload_id": theirs["id"]}).status_code == 404
    vid = _video(client, ha).json()
    assert client.patch(f"/api/items/{mine['id']}", headers=ha, json={"photo_upload_id": vid["id"]}).status_code == 400
    sec = _menu(client, ha)[0]["id"]
    assert client.post("/api/items", headers=ha, json={"section_id": sec, "name": "X", "photo_upload_id": theirs["id"]}).status_code == 404


# ── Videos ──────────────────────────────────────────────────────────────

def test_videos_upload_play_by_range_and_must_be_mp4(client):
    owner = sign_up(client)
    h = auth(owner["token"])
    r = _video(client, h)
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["kind"] == "video" and v["url"].endswith(".mp4")
    full = client.get(v["url"])
    assert full.status_code == 200 and full.headers["content-type"] == "video/mp4" and full.headers["accept-ranges"] == "bytes"
    part = client.get(v["url"], headers={"Range": "bytes=0-99"})
    assert part.status_code == 206 and len(part.content) == 100 and part.headers["content-range"] == f"bytes 0-99/{len(MP4)}"
    assert client.get(v["url"], headers={"Range": "bytes=999999-"}).status_code == 416
    assert _video(client, h, raw=b"<html><script>alert(1)</script>" + b" " * 50).status_code == 400
    assert _video(client, h, raw=png_bytes()).status_code == 400


def test_one_shops_uploads_have_a_ceiling(client, monkeypatch):
    import app.routers.screens as screens
    monkeypatch.setattr(screens, "MAX_STORE_BYTES", len(MP4) + 10)
    h = auth(sign_up(client)["token"])
    assert _video(client, h).status_code == 200
    r = _video(client, h)
    assert r.status_code == 400 and "space" in r.json()["detail"]


def test_video_and_styled_slides_need_the_right_media(client):
    owner = sign_up(client)
    h = auth(owner["token"])
    screen, tv = pair_tv(client, owner)
    sid = screen["id"]
    vid = _video(client, h).json()
    pic = _photo(client, h)
    ok = client.post(f"/api/screens/{sid}/slides", headers=h, json={"kind": "video", "upload_id": vid["id"], "seconds": 12})
    assert ok.status_code == 200, ok.text
    assert client.post(f"/api/screens/{sid}/slides", headers=h, json={"kind": "video", "upload_id": pic["id"]}).status_code == 422
    assert client.post(f"/api/screens/{sid}/slides", headers=h, json={"kind": "image", "upload_id": vid["id"]}).status_code == 422
    assert client.post(f"/api/screens/{sid}/slides", headers=h, json={"kind": "announcement", "style": "photo_caption",
                                                                       "title": "New!"}).status_code == 422
    styled = client.post(f"/api/screens/{sid}/slides", headers=h, json={"kind": "announcement", "style": "split",
                                                                          "title": "Pumpkin", "upload_id": pic["id"]})
    assert styled.status_code == 200, styled.text
    assert client.post(f"/api/screens/{sid}/slides", headers=h, json={"kind": "announcement", "style": "neon",
                                                                       "title": "x"}).status_code == 422
    slides = client.get(f"/api/tv/screen/{tv}").json()["slides"]
    assert slides[0]["video"] == vid["url"] and slides[0]["image"] is None
    assert slides[1]["style"] == "split" and slides[1]["image"] == pic["url"]


# ── Second language ─────────────────────────────────────────────────────

def test_a_second_language_reaches_the_website_and_screens(client):
    owner = sign_up(client, template="coffee")
    h = auth(owner["token"])
    assert client.patch("/api/store", headers=h, json={"alt_language": " Español "}).json()["alt_language"] == "Español"
    latte = _item(_menu(client, h), "Latte")
    client.patch(f"/api/items/{latte['id']}", headers=h, json={"name_alt": "Café con leche", "description_alt": "Suave."})
    sec = _menu(client, h)[0]
    client.patch(f"/api/sections/{sec['id']}", headers=h, json={"name_alt": "Especiales de hoy"})
    pub = client.get(f"/api/public/menu/{owner['store']['public_id']}").json()
    assert pub["store"]["alt_language"] == "Español"
    assert _item(pub["sections"], "Latte")["name_alt"] == "Café con leche"
    assert pub["sections"][0]["name_alt"] == "Especiales de hoy"
    screen, tv = pair_tv(client, owner)
    assert client.patch(f"/api/screens/{screen['id']}", headers=h, json={"language": "both"}).json()["language"] == "both"
    assert client.get(f"/api/tv/screen/{tv}").json()["screen"]["language"] == "both"
    assert client.patch(f"/api/screens/{screen['id']}", headers=h, json={"language": "klingon"}).status_code == 422
    assert client.patch("/api/store", headers=h, json={"alt_language": ""}).json()["alt_language"] is None


def test_import_reads_the_second_language(client):
    h = auth(sign_up(client, template="blank")["token"])
    csv = "section,name,name_alt\nCones,Kiddie,Infantil\n"
    assert client.post("/api/menu/import", headers=h, json={"format": "csv", "text": csv, "mode": "replace", "dry_run": False}).json()["imported"]
    assert _item(_menu(client, h), "Kiddie")["name_alt"] == "Infantil"


# ── Square photos ───────────────────────────────────────────────────────

def test_square_item_photos_come_in_once(client, monkeypatch):
    from test_square import _setup, fake as _fake_fixture  # noqa: F401  (reuse the fake Square)
    import app.square as sq
    from test_square import FakeSquare, category, item, var
    from cryptography.fernet import Fernet
    f = FakeSquare()
    downloads = []

    def http(method, url, headers, body):
        if url.startswith("https://images.square.test/"):
            downloads.append(url)
            return 200, png_bytes(color=(10, 120, 200))
        return f(method, url, headers, body)
    monkeypatch.setattr(sq, "_http", http)
    for k, v in {"SQUARE_APPLICATION_ID": "sq-app", "SQUARE_APPLICATION_SECRET": "app-secret",
                 "SQUARE_TOKEN_KEY": Fernet.generate_key().decode(), "SQUARE_WEBHOOK_SIGNATURE_KEY": "whsec",
                 "PUBLIC_URL": "https://menucontrol.example"}.items():
        monkeypatch.setenv(k, v)
    cone = item("I1", "Single Cone", [var("V1", "Regular", 575)], category="C1")
    cone["item_data"]["image_ids"] = ["IMG1"]
    f.put(category("C1", "Cones"), cone,
          {"id": "IMG1", "type": "IMAGE", "image_data": {"url": "https://images.square.test/cone.jpg"}})
    owner, h, _ = _setup(client, f)
    photo = _item(_menu(client, h), "Single Cone")["photo"]
    assert photo and photo.startswith("/media/") and downloads == ["https://images.square.test/cone.jpg"]
    client.post("/api/square/sync", headers=h)
    f.put(cone)                                           # changed in Square, same photo
    client.post("/api/square/sync", headers=h)
    assert len(downloads) == 1 and _item(_menu(client, h), "Single Cone")["photo"] == photo
    cone["item_data"]["image_ids"] = []
    f.put(cone)                                           # photo removed in Square
    client.post("/api/square/sync", headers=h)
    assert _item(_menu(client, h), "Single Cone")["photo"] is None
