from datetime import datetime, timedelta

from conftest import auth, pair_tv, sign_up

PROJECTOR = {"kind": "projector", "connection": "computer", "brand": "Epson", "model": "WXGA projector",
             "diagonal_in": 100, "res_width": 1280, "res_height": 800, "viewing_ft": 20,
             "aspect": 1.6, "text_scale": 1.1, "safe_margin": 0, "high_contrast": True}


def _setup(client):
    owner = sign_up(client)
    screen, token = pair_tv(client, owner)
    return owner, auth(owner["token"]), screen, token


def test_display_setup_reaches_the_tv_as_drawing_choices_only(client):
    owner, h, screen, token = _setup(client)
    r = client.put(f"/api/screens/{screen['id']}/display", headers=h, json=PROJECTOR)
    assert r.status_code == 200, r.text
    assert r.json()["display"]["model"] == "WXGA projector" and r.json()["orientation"] == "landscape"
    sent = client.get(f"/api/tv/screen/{token}").json()["screen"]["display"]
    assert sent == {"aspect": 1.6, "text_scale": 1.1, "safe_margin": 0, "high_contrast": True}   # no make or model


def test_portrait_mounting_sets_portrait(client):
    owner, h, screen, token = _setup(client)
    tall = {**PROJECTOR, "kind": "tv", "aspect": 9 / 16, "high_contrast": False}
    assert client.put(f"/api/screens/{screen['id']}/display", headers=h, json=tall).json()["orientation"] == "portrait"
    r = client.delete(f"/api/screens/{screen['id']}/display", headers=h)
    assert r.json()["display"] is None and r.json()["orientation"] == "auto"
    assert client.get(f"/api/tv/screen/{token}").json()["screen"]["display"] is None


def test_display_validation(client):
    owner, h, screen, _ = _setup(client)
    url = f"/api/screens/{screen['id']}/display"
    for bad in ({"kind": "hologram"}, {"connection": "telepathy"}, {"aspect": 0}, {"aspect": 9}, {"aspect": 0.1},
                {"text_scale": 5}, {"safe_margin": 0.5}, {"diagonal_in": 2}, {"viewing_ft": 0}, {"res_width": 10}):
        assert client.put(url, headers=h, json={**PROJECTOR, **bad}).status_code == 422, bad


def test_edge_test_card_turns_on_and_off_and_changes_the_feed(client):
    owner, h, screen, token = _setup(client)
    tag = client.get(f"/api/tv/screen/{token}").headers["etag"]
    r = client.post(f"/api/screens/{screen['id']}/test", headers=h)
    assert r.json()["testing_until"]
    on = client.get(f"/api/tv/screen/{token}", headers={"If-None-Match": tag})
    assert on.status_code == 200 and on.json()["test_pattern"] is True
    client.delete(f"/api/screens/{screen['id']}/test", headers=h)
    assert client.get(f"/api/tv/screen/{token}").json()["test_pattern"] is False


def test_edge_test_ends_by_itself(client):
    from app.db import SessionLocal
    from app.models import Screen
    owner, h, screen, token = _setup(client)
    client.post(f"/api/screens/{screen['id']}/test", headers=h)
    db = SessionLocal()
    s = db.get(Screen, screen["id"])
    s.test_until = datetime.utcnow() - timedelta(seconds=1)
    db.commit()
    db.close()
    assert client.get(f"/api/tv/screen/{token}").json()["test_pattern"] is False


def test_tv_reports_its_window_size(client):
    owner, h, screen, token = _setup(client)
    client.get(f"/api/tv/screen/{token}", headers={"X-Display": "960x540@2", "User-Agent": "Tizen TV browser"})
    rep = client.get("/api/screens", headers=h).json()[0]["reported"]
    assert (rep["width"], rep["height"], rep["dpr"]) == (960, 540, 2.0) and "Tizen" in rep["browser"]
    # A changed size is recorded straight away, not after the once-a-minute write.
    client.get(f"/api/tv/screen/{token}", headers={"X-Display": "1080x1920@1"})
    assert client.get("/api/screens", headers=h).json()[0]["reported"]["width"] == 1080
    # Nonsense is ignored rather than stored.
    for junk in ("huge", "99999x1@1", "1920x1080@50", "1920x1080"):
        client.get(f"/api/tv/screen/{token}", headers={"X-Display": junk})
    assert client.get("/api/screens", headers=h).json()[0]["reported"]["width"] == 1080


def test_display_routes_refuse_another_stores_screen(client, two_stores):
    a, b = two_stores
    b_screen, b_token = pair_tv(client, b)
    before = client.get(f"/api/tv/screen/{b_token}").json()
    ha = auth(a["token"])
    for method, path, body in (("put", f"/api/screens/{b_screen['id']}/display", PROJECTOR),
                               ("delete", f"/api/screens/{b_screen['id']}/display", None),
                               ("post", f"/api/screens/{b_screen['id']}/test", None),
                               ("delete", f"/api/screens/{b_screen['id']}/test", None)):
        kwargs = {"headers": ha, **({"json": body} if body else {})}
        assert getattr(client, method)(path, **kwargs).status_code == 404, path
    assert client.get(f"/api/tv/screen/{b_token}").json() == before
