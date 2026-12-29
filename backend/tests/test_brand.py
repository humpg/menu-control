from conftest import auth, pair_tv, png_bytes, sign_up

GOOD = {"primary": "#1f5f6b", "accent": "#F08A5D", "background": "#F6F1E7", "text": "#1D3B40",
        "heading_font": "playfair", "body_font": "inter", "scale": 110, "line_height": 1.5}


def test_theme_saves_and_reaches_the_public_menu_and_tv(client):
    owner = sign_up(client)
    h = auth(owner["token"])
    screen, token = pair_tv(client, owner)
    pid = owner["store"]["public_id"]
    tag = client.get(f"/api/public/menu/{pid}").headers["etag"]
    tv_tag = client.get(f"/api/tv/screen/{token}").headers["etag"]
    r = client.put("/api/store/theme", headers=h, json=GOOD)
    assert r.status_code == 200, r.text
    assert r.json()["theme"]["primary"] == "#1F5F6B"            # normalized to upper case
    pub = client.get(f"/api/public/menu/{pid}", headers={"If-None-Match": tag})
    assert pub.status_code == 200 and pub.json()["store"]["theme"]["heading_font"] == "playfair"
    assert client.get(f"/api/tv/screen/{token}", headers={"If-None-Match": tv_tag}).status_code == 200


def test_theme_validation(client):
    h = auth(sign_up(client)["token"])
    for bad in ({"primary": "red"}, {"accent": "#12345"}, {"heading_font": "comic-sans"}, {"scale": 40},
                {"scale": 200}, {"line_height": 3}):
        assert client.put("/api/store/theme", headers=h, json={**GOOD, **bad}).status_code == 422, bad


def test_logo_shows_everywhere_and_cannot_be_deleted_while_in_use(client):
    owner = sign_up(client)
    h = auth(owner["token"])
    up = client.post("/api/uploads", headers=h, files={"file": ("logo.png", png_bytes(mode="RGBA", color=(0, 0, 0, 0)), "image/png")}).json()
    r = client.put("/api/store/theme", headers=h, json={**GOOD, "logo_upload_id": up["id"]})
    assert r.json()["logo"] == up["url"]
    assert client.get(f"/api/public/menu/{owner['store']['public_id']}").json()["store"]["logo"] == up["url"]
    assert client.delete(f"/api/uploads/{up['id']}", headers=h).status_code == 400
    client.put("/api/store/theme", headers=h, json=GOOD)          # logo removed
    assert client.get("/api/me", headers=h).json()["store"]["logo"] is None
    assert client.delete(f"/api/uploads/{up['id']}", headers=h).status_code == 200


def test_another_stores_upload_cannot_be_a_logo(client, two_stores):
    a, b = two_stores
    up = client.post("/api/uploads", headers=auth(b["token"]), files={"file": ("p.png", png_bytes(), "image/png")}).json()
    r = client.put("/api/store/theme", headers=auth(a["token"]), json={**GOOD, "logo_upload_id": up["id"]})
    assert r.status_code == 404
    assert client.get("/api/me", headers=auth(a["token"])).json()["store"]["logo"] is None
