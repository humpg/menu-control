"""Owner and managers: invites by link, what managers can't do, removal."""
from datetime import datetime, timedelta

from conftest import auth, sign_up


def _invite(client, owner_h):
    r = client.post("/api/team/invites", headers=owner_h)
    assert r.status_code == 200, r.text
    return r.json()["token"]


def _join(client, token, email="manager@a.test", password="manager pass 1"):
    return client.post(f"/api/join/{token}", json={"email": email, "password": password})


def test_an_invite_makes_a_manager_of_that_shop(client):
    owner = sign_up(client, store_name="Seaside")
    ho = auth(owner["token"])
    tok = _invite(client, ho)
    assert client.get(f"/api/join/{tok}").json() == {"store_name": "Seaside", "role": "manager"}
    r = _join(client, tok)
    assert r.status_code == 200, r.text
    hm = auth(r.json()["token"])
    me = client.get("/api/me", headers=hm).json()
    assert me["user"]["role"] == "manager" and me["store"]["public_id"] == owner["store"]["public_id"]
    # Managers run the menu like the owner does.
    sec = client.get("/api/menu", headers=hm).json()["sections"][0]
    assert client.patch(f"/api/sections/{sec['id']}", headers=hm, json={"name": "Today"}).status_code == 200
    # The invite is single-use.
    assert _join(client, tok, email="other@a.test").status_code == 404
    assert client.get(f"/api/join/{tok}").status_code == 404
    team = client.get("/api/team", headers=ho).json()
    assert [(m["email"], m["role"]) for m in team["members"]] == [("owner@a.test", "owner"), ("manager@a.test", "manager")]
    assert team["invites"] == []


def test_managers_cannot_do_the_owners_things(client):
    owner = sign_up(client)
    hm = auth(_join(client, _invite(client, auth(owner["token"]))).json()["token"])
    assert client.post("/api/team/invites", headers=hm).status_code == 403
    assert client.get("/api/account/export", headers=hm).status_code == 403
    assert client.request("DELETE", "/api/account", headers=hm, json={"password": "manager pass 1", "store_name": "Shop A"}).status_code == 403
    assert client.post("/api/square/connect", headers=hm).status_code == 403
    assert client.delete("/api/square", headers=hm).status_code == 403
    owner_id = client.get("/api/team", headers=hm).json()["members"][0]["id"]
    assert client.delete(f"/api/team/members/{owner_id}", headers=hm).status_code == 403
    assert "invites" not in client.get("/api/team", headers=hm).json()
    assert client.get("/api/account/export", headers=auth(owner["token"])).status_code == 200


def test_invites_expire_and_can_be_cancelled(client):
    from app.db import SessionLocal
    from app.models import Invite
    ho = auth(sign_up(client)["token"])
    old, keep = _invite(client, ho), _invite(client, ho)
    db = SessionLocal()
    db.query(Invite).order_by(Invite.id).first().expires_at = datetime.utcnow() - timedelta(seconds=1)
    db.commit()
    db.close()
    assert _join(client, old).status_code == 404
    pending = client.get("/api/team", headers=ho).json()["invites"]
    assert len(pending) == 1
    assert client.delete(f"/api/team/invites/{pending[0]['id']}", headers=ho).status_code == 200
    assert _join(client, keep).status_code == 404


def test_removing_a_manager_ends_their_sign_in(client):
    ho = auth(sign_up(client)["token"])
    hm = auth(_join(client, _invite(client, ho)).json()["token"])
    mid = next(m["id"] for m in client.get("/api/team", headers=ho).json()["members"] if m["role"] == "manager")
    assert client.delete(f"/api/team/members/{mid}", headers=ho).status_code == 200
    assert client.get("/api/menu", headers=hm).status_code == 401
    me_id = next(m["id"] for m in client.get("/api/team", headers=ho).json()["members"] if m["you"])
    assert client.delete(f"/api/team/members/{me_id}", headers=ho).status_code == 400   # not the owner


def test_teams_are_kept_apart(client, two_stores):
    a, b = two_stores
    ha, hb = auth(a["token"]), auth(b["token"])
    hm = auth(_join(client, _invite(client, ha)).json()["token"])
    assert client.get("/api/me", headers=hm).json()["store"]["public_id"] == a["store"]["public_id"]
    a_manager = next(m["id"] for m in client.get("/api/team", headers=ha).json()["members"] if m["role"] == "manager")
    assert client.delete(f"/api/team/members/{a_manager}", headers=hb).status_code == 404
    inv_a = client.get("/api/team", headers=ha).json()
    _invite(client, ha)
    a_invite = client.get("/api/team", headers=ha).json()["invites"][0]["id"]
    assert client.delete(f"/api/team/invites/{a_invite}", headers=hb).status_code == 404
    assert [m["email"] for m in client.get("/api/team", headers=hb).json()["members"]] == ["owner@b.test"]


def test_join_needs_a_new_email_and_a_real_password(client):
    ho = auth(sign_up(client)["token"])
    tok = _invite(client, ho)
    assert _join(client, tok, email="owner@a.test").status_code == 409
    assert _join(client, tok, password="short").status_code == 422
    assert _join(client, tok, email="not-an-email").status_code == 422
    assert _join(client, tok).status_code == 200
