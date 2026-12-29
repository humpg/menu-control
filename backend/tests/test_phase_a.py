"""Calories, sections shown only at certain hours, the QR code on screens,
and offline-screen alerts."""
from datetime import datetime, timedelta, timezone

import pytest

from conftest import auth, pair_tv, sign_up


def _menu(client, h):
    return client.get("/api/menu", headers=h).json()["sections"]


def _public(client, owner, headers=None):
    return client.get(f"/api/public/menu/{owner['store']['public_id']}", headers=headers or {})


def _item(sections, name):
    return next(i for s in sections for i in s["items"] if i["name"] == name)


@pytest.fixture
def clock(monkeypatch):
    """Set the shop clock: clock(datetime in UTC)."""
    from app import schedule
    state = {}
    monkeypatch.setattr(schedule, "utcnow", lambda: state["now"])

    def set_(dt):
        state["now"] = dt.replace(tzinfo=timezone.utc)
    return set_


# ── Calories ────────────────────────────────────────────────────────────

def test_calories_show_unless_the_shop_turns_them_off(client):
    owner = sign_up(client, template="coffee")
    h = auth(owner["token"])
    latte = _item(_menu(client, h), "Latte")
    assert client.patch(f"/api/items/{latte['id']}", headers=h, json={"calories": " 190–250 "}).json()["calories"] == "190–250"
    assert _item(_public(client, owner).json()["sections"], "Latte")["calories"] == "190–250"
    assert client.patch("/api/store", headers=h, json={"show_calories": False}).json()["show_calories"] is False
    assert _item(_public(client, owner).json()["sections"], "Latte")["calories"] is None
    assert client.patch(f"/api/items/{latte['id']}", headers=h, json={"calories": "x" * 21}).status_code == 422
    assert client.patch(f"/api/items/{latte['id']}", headers=h, json={"calories": ""}).json()["calories"] is None


def test_import_reads_calories(client):
    owner = sign_up(client, template="blank")
    h = auth(owner["token"])
    r = client.post("/api/menu/import", headers=h, json={"format": "csv", "mode": "replace", "dry_run": False,
                                                         "text": "section,name,calories\nCones,Kiddie,180\n"})
    assert r.json()["imported"]
    assert _item(_menu(client, h), "Kiddie")["calories"] == "180"


# ── Sections by time of day ─────────────────────────────────────────────

def test_a_breakfast_section_comes_and_goes(client, clock):
    owner = sign_up(client, template="coffee")       # America/New_York
    h = auth(owner["token"])
    sec = _menu(client, h)[0]
    r = client.patch(f"/api/sections/{sec['id']}", headers=h, json={"start_time": "06:00", "end_time": "11:00", "days": [0, 1, 2, 3, 4]})
    assert r.status_code == 200, r.text
    assert (r.json()["start_time"], r.json()["end_time"], r.json()["days"]) == ("06:00", "11:00", [0, 1, 2, 3, 4])

    clock(datetime(2026, 11, 4, 13, 0))              # Wed 8:00 am in New York
    breakfast = _public(client, owner)
    assert sec["name"] in [s["name"] for s in breakfast.json()["sections"]]
    tag = breakfast.headers["etag"]
    assert _public(client, owner, {"If-None-Match": tag}).status_code == 304

    clock(datetime(2026, 11, 4, 17, 0))              # Wed noon: off, with nothing written
    lunch = _public(client, owner, {"If-None-Match": tag})
    assert lunch.status_code == 200 and sec["name"] not in [s["name"] for s in lunch.json()["sections"]]

    clock(datetime(2026, 11, 7, 13, 0))              # Saturday 8 am: not a weekday
    assert sec["name"] not in [s["name"] for s in _public(client, owner).json()["sections"]]
    # The owner still sees and edits it.
    assert sec["name"] in [s["name"] for s in _menu(client, h)]
    # Clearing the hours brings it back.
    client.patch(f"/api/sections/{sec['id']}", headers=h, json={"start_time": None, "end_time": None, "days": []})
    assert sec["name"] in [s["name"] for s in _public(client, owner).json()["sections"]]


def test_a_late_night_window_wraps_midnight_and_reaches_the_tv(client, clock):
    owner = sign_up(client, template="coffee")
    h = auth(owner["token"])
    sec = _menu(client, h)[0]
    client.patch(f"/api/sections/{sec['id']}", headers=h, json={"start_time": "21:00", "end_time": "02:00"})
    _screen, tv = pair_tv(client, owner)
    clock(datetime(2026, 11, 5, 4, 30))              # 11:30 pm in New York
    assert sec["id"] in [s["id"] for s in client.get(f"/api/tv/screen/{tv}").json()["menu"]["sections"]]
    clock(datetime(2026, 11, 5, 15, 0))              # 10 am
    assert sec["id"] not in [s["id"] for s in client.get(f"/api/tv/screen/{tv}").json()["menu"]["sections"]]


def test_section_hours_are_checked(client):
    owner = sign_up(client)
    h = auth(owner["token"])
    sid = _menu(client, h)[0]["id"]
    for bad in ({"start_time": "25:00"}, {"end_time": "9am"}, {"days": [7]}, {"days": [-1]}):
        assert client.patch(f"/api/sections/{sid}", headers=h, json=bad).status_code == 422, bad


# ── QR code on screens ──────────────────────────────────────────────────

def test_the_screen_qr_points_at_the_shops_menu_page(client, monkeypatch):
    monkeypatch.setenv("PUBLIC_URL", "https://menucontrol.example/")
    owner = sign_up(client)
    screen, tv = pair_tv(client, owner)
    assert "qr_url" not in client.get(f"/api/tv/screen/{tv}").json()
    r = client.patch(f"/api/screens/{screen['id']}", headers=auth(owner["token"]), json={"show_qr": True})
    assert r.json()["show_qr"] is True
    body = client.get(f"/api/tv/screen/{tv}").json()
    assert body["qr_url"] == f"https://menucontrol.example/m/{owner['store']['public_id']}"
    assert body["screen"]["show_qr"] is True


def test_with_no_address_set_a_screen_shows_no_qr(client, monkeypatch):
    """It used to fall back to the hosted site's address, which would send
    another copy's customers to a page that isn't theirs."""
    monkeypatch.delenv("PUBLIC_URL", raising=False)
    owner = sign_up(client)
    screen, tv = pair_tv(client, owner)
    client.patch(f"/api/screens/{screen['id']}", headers=auth(owner["token"]), json={"show_qr": True})
    assert "qr_url" not in client.get(f"/api/tv/screen/{tv}").json()


# ── Offline alerts ──────────────────────────────────────────────────────

@pytest.fixture
def outbox(monkeypatch):
    from app import mailer
    sent = []
    monkeypatch.setattr(mailer, "send", lambda to, subject, text: sent.append((to, subject, text)) or True)
    return sent


def _check():
    from app.alerts import check_screens
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        return [s.name for s in check_screens(db)]
    finally:
        db.close()


def _seen(screen_id, ago):
    from app.db import SessionLocal
    from app.models import Screen
    db = SessionLocal()
    s = db.get(Screen, screen_id)
    s.last_seen_at = datetime.now(timezone.utc).replace(tzinfo=None) - ago
    db.commit()
    db.close()


def test_an_offline_screen_alerts_once_and_clears_when_back(client, outbox):
    owner = sign_up(client, store_name="Seaside")
    screen, tv = pair_tv(client, owner, name="Front Counter")
    client.get(f"/api/tv/screen/{tv}")
    assert _check() == []                                       # just seen
    _seen(screen["id"], timedelta(minutes=12))
    assert _check() == ["Front Counter"]
    assert [(to, subj) for to, subj, _ in outbox] == [("owner@a.test", "Front Counter is offline")]
    assert "Seaside" in outbox[0][2]
    assert _check() == [] and len(outbox) == 1                  # once per outage
    listed = client.get("/api/screens", headers=auth(owner["token"])).json()[0]
    assert listed["offline_since"] is not None and listed["online"] is False
    client.get(f"/api/tv/screen/{tv}")                          # back on
    assert client.get("/api/screens", headers=auth(owner["token"])).json()[0]["offline_since"] is None
    _seen(screen["id"], timedelta(minutes=15))
    assert _check() == ["Front Counter"] and len(outbox) == 2   # a new outage alerts again


def test_no_alert_when_switched_off_or_long_gone(client, outbox):
    owner = sign_up(client)
    a, _ = pair_tv(client, owner, name="Window")
    b, _ = pair_tv(client, owner, name="Back")
    client.patch(f"/api/screens/{a['id']}", headers=auth(owner["token"]), json={"alerts": False})
    _seen(a["id"], timedelta(minutes=30))
    _seen(b["id"], timedelta(days=2))
    assert _check() == [] and outbox == []


def test_alerts_go_only_to_that_shops_team(client, outbox, two_stores):
    a, b = two_stores
    screen, _ = pair_tv(client, a, name="A screen")
    pair_tv(client, b, name="B screen")
    _seen(screen["id"], timedelta(minutes=11))
    assert _check() == ["A screen"]
    assert {to for to, _, _ in outbox} == {"owner@a.test"}
    assert client.get("/api/screens", headers=auth(b["token"])).json()[0]["offline_since"] is None
