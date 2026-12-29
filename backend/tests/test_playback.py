from datetime import datetime, timezone

import pytest

from conftest import auth, pair_tv, sign_up


def _play(client, token, etag=None):
    return client.get(f"/api/tv/screen/{token}", headers={"If-None-Match": etag} if etag else {})


def test_feed_carries_menu_settings_and_theme(client):
    owner = sign_up(client, template="coffee", store_name="Bean There")
    screen, token = pair_tv(client, owner)
    body = _play(client, token).json()
    assert body["screen"]["name"] == "Front counter" and body["screen"]["layout"] == "columns"
    assert body["menu"]["store"]["name"] == "Bean There"
    assert body["menu"]["store"]["theme"]["heading_font"] == "playfair"
    assert [s["name"] for s in body["menu"]["sections"]][:2] == ["Today's Specials", "Espresso"]
    # The TV never sees its own token or other screens' details.
    assert "token" not in body["screen"]


def test_304_until_something_changes_then_200(client):
    owner = sign_up(client, template="coffee")
    h = auth(owner["token"])
    screen, token = pair_tv(client, owner)
    first = _play(client, token)
    tag = first.headers["etag"]
    assert _play(client, token, tag).status_code == 304

    item = client.get("/api/menu", headers=h).json()["sections"][0]["items"][0]
    client.patch(f"/api/items/{item['id']}", headers=h, json={"is_sold_out": True})
    r = _play(client, token, tag)
    assert r.status_code == 200
    sold = next(i for i in r.json()["menu"]["sections"][0]["items"] if i["id"] == item["id"])
    assert sold["is_sold_out"] is True
    tag = r.headers["etag"]

    client.patch(f"/api/screens/{screen['id']}", headers=h, json={"layout": "featured"})
    r = _play(client, token, tag)
    assert r.status_code == 200 and r.json()["screen"]["layout"] == "featured"


def test_screen_shows_only_chosen_sections(client):
    owner = sign_up(client, template="bakery")
    h = auth(owner["token"])
    screen, token = pair_tv(client, owner)
    sections = client.get("/api/menu", headers=h).json()["sections"]
    keep = [sections[2]["id"], sections[0]["id"]]
    client.patch(f"/api/screens/{screen['id']}", headers=h, json={"section_ids": keep})
    shown = [s["id"] for s in _play(client, token).json()["menu"]["sections"]]
    assert shown == [sections[0]["id"], sections[2]["id"]]   # menu order, not the order picked
    client.patch(f"/api/screens/{screen['id']}", headers=h, json={"show_all_sections": True})
    assert len(_play(client, token).json()["menu"]["sections"]) == len(sections)


def test_last_seen_is_written_but_never_moves_the_menu_version(client):
    owner = sign_up(client)
    screen, token = pair_tv(client, owner)
    pid = owner["store"]["public_id"]
    tag = client.get(f"/api/public/menu/{pid}").headers["etag"]
    _play(client, token)
    listed = client.get("/api/screens", headers=auth(owner["token"])).json()[0]
    assert listed["online"] is True and listed["last_seen_at"]
    assert client.get(f"/api/public/menu/{pid}", headers={"If-None-Match": tag}).status_code == 304


def test_screen_settings_validation(client):
    owner = sign_up(client)
    h = auth(owner["token"])
    screen, _ = pair_tv(client, owner)
    for bad in ({"orientation": "sideways"}, {"rotate": 45}, {"layout": "carousel"}, {"columns": 9},
                {"page_seconds": 1}, {"name": ""}):
        assert client.patch(f"/api/screens/{screen['id']}", headers=h, json=bad).status_code == 422, bad


@pytest.fixture
def clock(monkeypatch):
    """Set the server's clock: clock("2026-11-06 12:30") in UTC."""
    import app.schedule as sched
    def set_to(text):
        when = datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
        monkeypatch.setattr(sched, "utcnow", lambda: when)
    return set_to


def test_slide_schedule_switches_the_feed_with_nothing_written(client, clock):
    owner = sign_up(client)   # America/New_York: UTC-5 in November
    h = auth(owner["token"])
    screen, token = pair_tv(client, owner)
    r = client.post(f"/api/screens/{screen['id']}/slides", headers=h, json={
        "title": "Lunch special", "body": "Soup and a sandwich, $9", "days": [4], "start_time": "11:00", "end_time": "14:00"})
    assert r.status_code == 200, r.text

    clock("2026-11-06 17:30")   # Friday 12:30 at the shop
    on = _play(client, token)
    assert [s["title"] for s in on.json()["slides"]] == ["Lunch special"]

    clock("2026-11-06 19:30")   # Friday 14:30 — over
    off = _play(client, token, on.headers["etag"])
    assert off.status_code == 200 and off.json()["slides"] == []

    clock("2026-11-07 17:30")   # Saturday lunchtime — wrong day
    assert _play(client, token).json()["slides"] == []


def test_schedule_rules():
    from types import SimpleNamespace as S
    from app.schedule import on_air
    def at(text):
        return datetime.strptime(text, "%Y-%m-%d %H:%M")
    base = dict(is_active=True, start_date=None, end_date=None, days=None, start_time=None, end_time=None)
    assert on_air(S(**base), at("2026-11-06 03:00"))
    assert not on_air(S(**{**base, "is_active": False}), at("2026-11-06 03:00"))
    holiday = {**base, "start_date": "2026-12-20", "end_date": "2026-12-24"}
    assert not on_air(S(**holiday), at("2026-12-19 23:59"))
    assert on_air(S(**holiday), at("2026-12-24 23:59"))
    assert not on_air(S(**holiday), at("2026-12-25 00:00"))
    late = {**base, "start_time": "21:00", "end_time": "02:00"}   # past midnight
    assert on_air(S(**late), at("2026-11-06 23:00")) and on_air(S(**late), at("2026-11-07 01:59"))
    assert not on_air(S(**late), at("2026-11-07 02:00")) and not on_air(S(**late), at("2026-11-06 20:59"))
    assert not on_air(S(**{**base, "start_time": "10:00"}), at("2026-11-06 09:59"))
    assert not on_air(S(**{**base, "end_time": "10:00"}), at("2026-11-06 10:00"))


def test_slide_validation(client):
    owner = sign_up(client)
    h = auth(owner["token"])
    screen, _ = pair_tv(client, owner)
    url = f"/api/screens/{screen['id']}/slides"
    for bad in ({"title": ""}, {"kind": "video", "title": "x"}, {"kind": "image"}, {"title": "x", "start_time": "25:00"},
                {"title": "x", "start_date": "12/24/2026"}, {"title": "x", "days": [7]}, {"title": "x", "seconds": 1}):
        assert client.post(url, headers=h, json=bad).status_code == 422, bad
