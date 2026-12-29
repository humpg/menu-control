"""Plans and paying for Pro, against a fake Stripe.

Only the network call (`billing._http`) is replaced; the plan rules, the
Pro checks on each route, Checkout, the webhook and its signature are the
real code.
"""
import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest

from conftest import auth, pair_tv, png_bytes, sign_up

MP4 = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2" + b"\x00" * 2000


class FakeStripe:
    def __init__(self):
        self.calls = []
        self.sessions = {}
        self.sub = None

    def subscribe(self, store_id, status="active", quantity=1):
        self.sub = {"id": "sub_1", "object": "subscription", "customer": "cus_1", "status": status,
                    "cancel_at_period_end": False, "metadata": {"store_id": str(store_id)},
                    "items": {"data": [{"id": "si_1", "quantity": quantity,
                                        "current_period_end": int(time.time()) + 30 * 86400}]}}

    def __call__(self, method, url, headers, body):
        u = urlparse(url)
        form = {k: v[0] for k, v in parse_qs(body.decode()).items()} if body else {}
        self.calls.append((method, u.path, form, headers))
        assert headers["Authorization"] == "Bearer sk_test_x"
        ok = lambda d: (200, json.dumps(d).encode())
        if method == "POST" and u.path == "/v1/checkout/sessions":
            cid = f"cs_{len(self.sessions) + 1}"
            self.sessions[cid] = form
            return ok({"id": cid, "url": f"https://checkout.stripe.test/{cid}"})
        if method == "GET" and u.path.startswith("/v1/checkout/sessions/"):
            form = self.sessions.get(u.path.rsplit("/", 1)[-1])
            if form is None:
                return 404, b'{"error": {"message": "No such checkout session"}}'
            self.subscribe(int(form["client_reference_id"]), quantity=int(form["line_items[0][quantity]"]))
            return ok({"id": "cs", "client_reference_id": form["client_reference_id"], "customer": "cus_1",
                       "subscription": "sub_1"})
        if u.path == "/v1/subscriptions/sub_1":
            if method == "DELETE":
                self.sub["status"] = "canceled"
            return ok(self.sub)
        if method == "POST" and u.path == "/v1/subscription_items/si_1":
            self.sub["items"]["data"][0]["quantity"] = int(form["quantity"])
            return ok(self.sub["items"]["data"][0])
        if method == "POST" and u.path == "/v1/billing_portal/sessions":
            return ok({"url": f"https://billing.stripe.test/{form['customer']}"})
        return 404, b'{"error": {"message": "Unknown"}}'


@pytest.fixture
def stripe(monkeypatch):
    import app.billing as b
    f = FakeStripe()
    monkeypatch.setattr(b, "_http", f)
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_x")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_x")
    monkeypatch.setenv("STRIPE_PRICE_ID", "price_pro")
    monkeypatch.setenv("PUBLIC_URL", "https://menucontrol.example")
    return f


def _set(**fields):
    from app.db import SessionLocal
    from app.models import Store
    db = SessionLocal()
    db.query(Store).update(fields)
    db.commit()
    db.close()


def _trial_over():
    _set(trial_ends_at=datetime.utcnow() - timedelta(minutes=1))


def _signed(event, secret="whsec_x", t=None):
    payload = json.dumps(event).encode()
    t = t or int(time.time())
    sig = hmac.new(secret.encode(), f"{t}.".encode() + payload, hashlib.sha256).hexdigest()
    return payload, {"Stripe-Signature": f"t={t},v1={sig}", "Content-Type": "application/json"}


def _plan(client, h):
    return client.get("/api/billing", headers=h).json()


def test_billing_off_means_pro_for_everyone(client):
    h = auth(sign_up(client)["token"])
    p = _plan(client, h)
    assert p["plan"] == "pro" and p["why"] == "billing_off" and p["available"] is False
    assert client.post("/api/billing/checkout", headers=h).status_code == 503
    assert client.post("/api/locations", headers=h, json={"name": "Boardwalk"}).status_code == 200


def test_a_new_shop_has_a_14_day_trial_then_free(client, stripe):
    h = auth(sign_up(client)["token"])
    p = _plan(client, h)
    assert p["plan"] == "pro" and p["why"] == "trial" and p["trial_days_left"] == 14
    assert p["price"] == {"first": 20, "more": 5, "monthly": 20}
    _trial_over()
    p = _plan(client, h)
    assert p["plan"] == "free" and p["why"] == "free" and p["trial_days_left"] is None


def test_free_refuses_adding_pro_things(client, stripe):
    owner = sign_up(client)
    h = auth(owner["token"])
    _trial_over()
    sec = client.get("/api/menu", headers=h).json()["sections"][0]
    item = sec["items"][0]
    photo = client.post("/api/uploads", headers=h, files={"file": ("p.png", png_bytes(), "image/png")}).json()
    assert photo["id"]                                   # pictures themselves are Free (logo, picture slides)
    refused = [
        client.post("/api/locations", headers=h, json={"name": "Boardwalk"}),
        client.post("/api/team/invites", headers=h),
        client.patch(f"/api/items/{item['id']}", headers=h, json={"photo_upload_id": photo["id"]}),
        client.patch(f"/api/sections/{sec['id']}", headers=h, json={"start_time": "06:00", "end_time": "11:00"}),
        client.patch("/api/store", headers=h, json={"alt_language": "Español"}),
        client.patch(f"/api/items/{item['id']}", headers=h, json={"name_alt": "Vainilla"}),
        client.post("/api/uploads/video?width=1920&height=1080", headers=h, files={"file": ("v.mp4", MP4, "video/mp4")}),
    ]
    for r in refused:
        assert r.status_code == 402 and "Menu Control Pro" in r.json()["detail"], r.text
    # Two screens are Free; the third needs Pro.
    screen, _ = pair_tv(client, owner, "One")
    pair_tv(client, owner, "Two")
    start = client.post("/api/tv/pair").json()
    r = client.post("/api/screens/pair", headers=h, json={"code": start["code"], "name": "Three"})
    assert r.status_code == 402
    # A headline slide and a picture slide are Free; other styles aren't.
    base = f"/api/screens/{screen['id']}/slides"
    assert client.post(base, headers=h, json={"kind": "announcement", "title": "Hi"}).status_code == 200
    assert client.post(base, headers=h, json={"kind": "image", "upload_id": photo["id"]}).status_code == 200
    assert client.post(base, headers=h, json={"kind": "announcement", "title": "$3", "style": "price"}).status_code == 402
    # Everything basic still works.
    assert client.patch(f"/api/items/{item['id']}", headers=h, json={"name": "Vanilla Bean"}).status_code == 200


def test_pro_things_keep_working_after_pro_ends_and_can_be_removed(client, stripe):
    owner = sign_up(client)
    h = auth(owner["token"])
    sec = client.get("/api/menu", headers=h).json()["sections"][0]
    item = sec["items"][0]
    photo = client.post("/api/uploads", headers=h, files={"file": ("p.png", png_bytes(), "image/png")}).json()
    assert client.patch(f"/api/items/{item['id']}", headers=h, json={"photo_upload_id": photo["id"]}).status_code == 200
    window = {"start_time": "06:00", "end_time": "11:00", "days": [0, 1, 2]}
    assert client.patch(f"/api/sections/{sec['id']}", headers=h, json=window).status_code == 200
    screen, _ = pair_tv(client, owner, "One")
    slide = client.post(f"/api/screens/{screen['id']}/slides", headers=h,
                        json={"kind": "announcement", "title": "$3", "style": "price"}).json()
    _trial_over()
    # The editor sends every field back on each save: that isn't adding anything.
    full = {**window, "name": sec["name"]}
    assert client.patch(f"/api/sections/{sec['id']}", headers=h, json=full).status_code == 200
    assert client.patch(f"/api/items/{item['id']}", headers=h,
                        json={"name": "Vanilla Bean", "photo_upload_id": photo["id"]}).status_code == 200
    assert client.get("/api/menu", headers=h).json()["sections"][0]["start_time"] == "06:00"
    # Changing a Pro thing needs Pro; switching it off or removing it doesn't.
    assert client.patch(f"/api/sections/{sec['id']}", headers=h, json={"start_time": "07:00"}).status_code == 402
    assert client.patch(f"/api/slides/{slide['id']}", headers=h, json={"title": "$4"}).status_code == 402
    assert client.patch(f"/api/slides/{slide['id']}", headers=h, json={"is_active": False}).status_code == 200
    assert client.patch(f"/api/sections/{sec['id']}", headers=h,
                        json={"start_time": None, "end_time": None, "days": None}).status_code == 200
    assert client.patch(f"/api/items/{item['id']}", headers=h, json={"photo_upload_id": None}).status_code == 200


def test_checkout_carries_the_trial_and_bills_per_location(client, stripe):
    owner = sign_up(client)
    h = auth(owner["token"])
    client.post("/api/locations", headers=h, json={"name": "Boardwalk"})       # still in the trial
    assert _plan(client, h)["price"]["monthly"] == 25
    url = client.post("/api/billing/checkout", headers=h).json()["url"]
    form = stripe.sessions[url.rsplit("/", 1)[-1]]
    assert form["mode"] == "subscription" and form["line_items[0][price]"] == "price_pro"
    assert form["line_items[0][quantity]"] == "2" and form["customer_email"] == "owner@a.test"
    assert form["success_url"] == "https://menucontrol.example/app/plan?checkout={CHECKOUT_SESSION_ID}"
    left = int(form["subscription_data[trial_end]"]) - time.time()
    assert 13 * 86400 < left <= 14 * 86400
    # A trial with under two days left starts billing now (Stripe's minimum).
    _set(trial_ends_at=datetime.utcnow() + timedelta(hours=20))
    url = client.post("/api/billing/checkout", headers=h).json()["url"]
    assert "subscription_data[trial_end]" not in stripe.sessions[url.rsplit("/", 1)[-1]]


def test_back_from_checkout_is_pro_and_locations_change_the_quantity(client, stripe):
    owner = sign_up(client)
    h = auth(owner["token"])
    _trial_over()
    url = client.post("/api/billing/checkout", headers=h).json()["url"]
    p = client.post("/api/billing/checkout-done", headers=h, json={"session_id": url.rsplit("/", 1)[-1]}).json()
    assert p["plan"] == "pro" and p["why"] == "subscribed" and p["subscription"]["quantity"] == 1
    assert client.post("/api/billing/checkout", headers=h).status_code == 409
    loc = client.post("/api/locations", headers=h, json={"name": "Boardwalk"}).json()
    assert stripe.sub["items"]["data"][0]["quantity"] == 2
    assert _plan(client, h)["price"]["monthly"] == 25
    client.delete(f"/api/locations/{loc['id']}", headers=h)
    assert stripe.sub["items"]["data"][0]["quantity"] == 1
    assert client.post("/api/billing/portal", headers=h).json()["url"] == "https://billing.stripe.test/cus_1"


def test_webhook_signature_and_status_changes(client, stripe):
    owner = sign_up(client)
    h = auth(owner["token"])
    _trial_over()
    from app.db import SessionLocal
    from app.models import User
    db = SessionLocal()
    store_id = db.query(User).one().store_id
    db.close()
    stripe.subscribe(store_id)
    event = {"type": "customer.subscription.created", "data": {"object": stripe.sub}}
    payload, headers = _signed(event, secret="wrong")
    assert client.post("/api/billing/webhook", content=payload, headers=headers).status_code == 400
    payload, headers = _signed(event, t=int(time.time()) - 3600)                 # too old: a replay
    assert client.post("/api/billing/webhook", content=payload, headers=headers).status_code == 400
    assert _plan(client, h)["plan"] == "free"
    payload, headers = _signed(event)
    assert client.post("/api/billing/webhook", content=payload, headers=headers).status_code == 200
    assert _plan(client, h)["why"] == "subscribed"
    # A failed payment: still Pro while Stripe retries, with a warning.
    stripe.sub["status"] = "past_due"
    payload, headers = _signed({"type": "invoice.payment_failed",
                                "data": {"object": {"customer": "cus_1", "subscription": "sub_1"}}})
    client.post("/api/billing/webhook", content=payload, headers=headers)
    p = _plan(client, h)
    assert p["plan"] == "pro" and p["subscription"]["past_due"] is True
    # Stripe gives up, or the owner cancels: back to Free.
    stripe.sub["status"] = "canceled"
    payload, headers = _signed({"type": "customer.subscription.deleted", "data": {"object": stripe.sub}})
    client.post("/api/billing/webhook", content=payload, headers=headers)
    assert _plan(client, h)["plan"] == "free"


def test_only_the_owner_pays_and_shops_stay_apart(client, stripe):
    a = sign_up(client, "a@a.test", "Shop A")
    b = sign_up(client, "b@b.test", "Shop B")
    ha, hb = auth(a["token"]), auth(b["token"])
    url = client.post("/api/billing/checkout", headers=ha).json()["url"]
    r = client.post("/api/billing/checkout-done", headers=hb, json={"session_id": url.rsplit("/", 1)[-1]})
    assert r.status_code == 404 and _plan(client, hb)["why"] == "trial"
    # A manager sees the plan but can't buy or manage it.
    invite = client.post("/api/team/invites", headers=ha).json()
    m = client.post(f"/api/join/{invite['token']}", json={"email": "m@a.test", "password": "correct horse 2"}).json()
    hm = auth(m["token"])
    assert _plan(client, hm)["owner"] is False
    assert client.post("/api/billing/checkout", headers=hm).status_code == 403
    assert client.post("/api/billing/portal", headers=hm).status_code == 403


def test_comped_shops_and_shops_from_before_billing(client, stripe):
    h = auth(sign_up(client)["token"])
    _set(trial_ends_at=None)
    from app import billing
    from app.db import SessionLocal
    billing.ensure_plans(SessionLocal)
    p = _plan(client, h)
    assert p["plan"] == "pro" and p["why"] == "comp"
    assert client.post("/api/billing/checkout", headers=h).status_code == 409
    assert billing._comp_cli(["comp", "owner@a.test", "off"]) == 0
    assert _plan(client, h)["plan"] == "free"


def test_offline_alerts_are_pro(client, stripe, monkeypatch):
    owner = sign_up(client)
    screen, token = pair_tv(client, owner)
    client.get(f"/api/tv/screen/{token}")
    from app import alerts
    from app.db import SessionLocal
    from app.models import Screen
    db = SessionLocal()
    db.query(Screen).update({"last_seen_at": datetime.utcnow() - timedelta(minutes=30)})
    db.commit()
    _trial_over()
    assert alerts.check_screens(db) == []
    _set(trial_ends_at=datetime.utcnow() + timedelta(days=3))
    assert [s.id for s in alerts.check_screens(db)] == [screen["id"]]
    db.close()


def test_deleting_the_shop_cancels_the_subscription(client, stripe):
    owner = sign_up(client)
    h = auth(owner["token"])
    url = client.post("/api/billing/checkout", headers=h).json()["url"]
    client.post("/api/billing/checkout-done", headers=h, json={"session_id": url.rsplit("/", 1)[-1]})
    r = client.request("DELETE", "/api/account", headers=h, json={"password": "correct horse 1", "store_name": "Shop A"})
    assert r.status_code == 200, r.text
    assert stripe.sub["status"] == "canceled"
    assert ("DELETE", "/v1/subscriptions/sub_1") in [(c[0], c[1]) for c in stripe.calls]
