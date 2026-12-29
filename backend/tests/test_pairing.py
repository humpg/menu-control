from datetime import datetime, timedelta

from conftest import auth, pair_tv, sign_up


def test_full_pairing_handshake(client):
    owner = sign_up(client)
    start = client.post("/api/tv/pair").json()
    assert len(start["code"]) == 6 and len(start["secret"]) >= 32
    assert client.post("/api/tv/pair/status", json={"secret": start["secret"]}).json()["status"] == "waiting"

    # Typed with spaces, dashes and lower case, as people do.
    messy = f" {start['code'][:3].lower()}-{start['code'][3:]} "
    r = client.post("/api/screens/pair", headers=auth(owner["token"]), json={"code": messy, "name": "Counter"})
    assert r.status_code == 200 and r.json()["name"] == "Counter"

    done = client.post("/api/tv/pair/status", json={"secret": start["secret"]}).json()
    assert done["status"] == "paired" and done["token"] == r.json()["token"]
    # Collected once; the request is gone afterwards.
    assert client.post("/api/tv/pair/status", json={"secret": start["secret"]}).json()["status"] == "expired"
    assert client.get(f"/api/tv/screen/{done['token']}").status_code == 200


def test_a_code_cannot_be_claimed_twice(client, two_stores):
    a, b = two_stores
    start = client.post("/api/tv/pair").json()
    assert client.post("/api/screens/pair", headers=auth(a["token"]), json={"code": start["code"], "name": "A"}).status_code == 200
    r = client.post("/api/screens/pair", headers=auth(b["token"]), json={"code": start["code"], "name": "B"})
    assert r.status_code == 404
    assert client.get("/api/screens", headers=auth(b["token"])).json() == []


def test_the_code_alone_never_reveals_the_token(client):
    owner = sign_up(client)
    start = client.post("/api/tv/pair").json()
    client.post("/api/screens/pair", headers=auth(owner["token"]), json={"code": start["code"], "name": "TV"})
    for wrong in (start["code"] * 3, "x" * 40):
        assert client.post("/api/tv/pair/status", json={"secret": wrong}).json()["status"] == "expired"


def test_expired_codes_are_refused(client):
    from app.db import SessionLocal
    from app.models import PairingRequest
    owner = sign_up(client)
    start = client.post("/api/tv/pair").json()
    db = SessionLocal()
    req = db.query(PairingRequest).one()
    req.expires_at = datetime.utcnow() - timedelta(seconds=1)
    db.commit()
    db.close()
    assert client.post("/api/screens/pair", headers=auth(owner["token"]), json={"code": start["code"], "name": "TV"}).status_code == 404
    assert client.post("/api/tv/pair/status", json={"secret": start["secret"]}).json()["status"] == "expired"


def test_guessing_codes_is_rate_limited(client):
    owner = sign_up(client)
    codes = [client.post("/api/screens/pair", headers=auth(owner["token"]), json={"code": f"ZZZZ{n:02d}", "name": "TV"}).status_code
             for n in range(11)]
    assert codes[:10] == [404] * 10 and codes[10] == 429


def test_pairing_needs_a_signed_in_owner(client):
    start = client.post("/api/tv/pair").json()
    assert client.post("/api/screens/pair", json={"code": start["code"], "name": "TV"}).status_code == 401


def test_unpairing_and_new_link_send_the_tv_back_to_its_code(client):
    owner = sign_up(client)
    h = auth(owner["token"])
    screen, token = pair_tv(client, owner)
    fresh = client.post(f"/api/screens/{screen['id']}/new-link", headers=h).json()["token"]
    assert fresh != token
    assert client.get(f"/api/tv/screen/{token}").status_code == 404
    assert client.get(f"/api/tv/screen/{fresh}").status_code == 200
    client.delete(f"/api/screens/{screen['id']}", headers=h)
    assert client.get(f"/api/tv/screen/{fresh}").status_code == 404
