"""Menu Control's plans: Free, and Pro through a Stripe subscription.

  Free   one location, two screens, the whole menu editor, the website menu
         and allergen filter, staff phones, Look, QR codes, text slides,
         picture slides, the Square connection, the Instagram picture to
         share or download.
  Pro    $20 a month for the first location and $5 for each one after it:
         unlimited screens, more locations, managers, item photos, video
         slides and every slide style, menus by time of day, a second
         language, offline-screen alerts, posting straight to Instagram.

A new shop has Pro free for TRIAL_DAYS, with no card. After that it is on
Free unless it subscribes. Nothing a shop set up stops showing when Pro
ends: screens, photos, slides and time-of-day sections keep working as
they were. Adding or changing a Pro thing needs Pro (`require_pro`);
removing one never does.

Stripe holds the card, the invoices and the cancel button (Checkout and its
customer portal), so no card details reach Menu Control. The subscription has one
price, graduated: the first unit $20, every further unit $5, and its
quantity is the shop's number of locations, kept in step by
`sync_quantity`. Stripe tells us about changes through the webhook; each
event makes us fetch the subscription fresh, so events in any order, or
twice, come out the same.

Until STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET and STRIPE_PRICE_ID are set,
billing is off and every shop has Pro. Setup: docs/billing-setup.md.

    python -m app.billing comp <owner email> on|off     Pro at no charge
"""
import hashlib
import hmac
import json
import logging
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Location, Screen, Store, Subscription, User

log = logging.getLogger("menucontrol.billing")

TRIAL_DAYS = 14
FREE_SCREENS = 2
FIRST_LOCATION = 20       # dollars a month; must match the Stripe price's tiers
MORE_LOCATIONS = 5
API = "https://api.stripe.com"
PRO_STATUSES = {"active", "trialing", "past_due"}   # past_due: Stripe is still retrying the card
WEBHOOK_TOLERANCE = 300   # seconds


class BillingError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


def configured() -> bool:
    return all(os.environ.get(k) for k in ("STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET", "STRIPE_PRICE_ID"))


def monthly_price(locations: int) -> int:
    return FIRST_LOCATION + MORE_LOCATIONS * max(locations - 1, 0)


# ── The plan ─────────────────────────────────────────────────────────────

def subscription(db: Session, store: Store) -> Subscription | None:
    return db.query(Subscription).filter(Subscription.store_id == store.id).first()


def plan(db: Session, store: Store) -> dict:
    """{plan: pro|free, why: billing_off|comp|subscribed|trial|free, ...}"""
    sub = subscription(db, store)
    now = datetime.utcnow()
    if not configured():
        why = "billing_off"
    elif store.plan_comp:
        why = "comp"
    elif sub and sub.status in PRO_STATUSES:
        why = "subscribed"
    elif store.trial_ends_at and store.trial_ends_at > now:
        why = "trial"
    else:
        why = "free"
    out = {"plan": "free" if why == "free" else "pro", "why": why,
           "trial_ends_at": _iso(store.trial_ends_at) if why == "trial" else None,
           "trial_days_left": max(0, -(-int((store.trial_ends_at - now).total_seconds()) // 86400))
           if why == "trial" else None}
    if sub and sub.subscription_id:
        out["subscription"] = {"status": sub.status, "past_due": sub.status == "past_due",
                               "cancel_at_period_end": bool(sub.cancel_at_period_end),
                               "current_period_end": _iso(sub.current_period_end), "quantity": sub.quantity}
    return out


def is_pro(db: Session, store: Store) -> bool:
    return plan(db, store)["plan"] == "pro"


def require_pro(db: Session, store: Store, what: str):
    """For adding or changing something that's part of Pro. 402, with a
    sentence the dashboard can show as it is."""
    if not is_pro(db, store):
        raise HTTPException(402, f"{what} is part of Menu Control Pro. See Plan in your account to upgrade.")


def free_screens_left(db: Session, store: Store) -> bool:
    return db.query(Screen).filter(Screen.store_id == store.id).count() < FREE_SCREENS


def start_trial(store: Store):
    store.trial_ends_at = datetime.utcnow() + timedelta(days=TRIAL_DAYS)


def ensure_plans(session_factory):
    """At start-up: a shop from before billing (no trial date) gets Pro at
    no charge. That covers every shop that signed up by invitation, and the
    sample shops. Safe to run any number of times."""
    db = session_factory()
    try:
        for store in db.query(Store).filter(Store.trial_ends_at.is_(None)):
            store.plan_comp = True
            store.trial_ends_at = store.created_at or datetime.utcnow()
        db.commit()
    finally:
        db.close()


def locations(db: Session, store: Store) -> int:
    return max(1, db.query(Location).filter(Location.store_id == store.id).count())


# ── Stripe ───────────────────────────────────────────────────────────────

def _http(method: str, url: str, headers: dict, body: bytes | None):
    """The one network call (tests replace it). Returns (status, bytes)."""
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def _flatten(data: dict, prefix: str = "") -> list[tuple[str, str]]:
    """Stripe's form encoding: {"a": {"b": 1}} -> a[b]=1, lists as a[0]."""
    out = []
    for k, v in data.items():
        key = f"{prefix}[{k}]" if prefix else str(k)
        if isinstance(v, dict):
            out += _flatten(v, key)
        elif isinstance(v, list):
            for i, x in enumerate(v):
                out += _flatten(x, f"{key}[{i}]") if isinstance(x, dict) else [(f"{key}[{i}]", str(x))]
        elif v is not None:
            out.append((key, "true" if v is True else "false" if v is False else str(v)))
    return out


def _call(method: str, path: str, data: dict | None = None, idempotency: str | None = None) -> dict:
    headers = {"Authorization": f"Bearer {os.environ.get('STRIPE_SECRET_KEY', '')}"}
    body = None
    url = API + path
    if data and method == "GET":
        url += "?" + urllib.parse.urlencode(_flatten(data))
    elif data is not None:
        body = urllib.parse.urlencode(_flatten(data)).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    if idempotency:
        headers["Idempotency-Key"] = idempotency
    try:
        status, raw = _http(method, url, headers, body)
    except OSError as e:
        raise BillingError(f"Stripe couldn't be reached ({e}).")
    try:
        out = json.loads(raw or b"{}")
    except ValueError:
        out = {}
    if status >= 400:
        msg = (out.get("error") or {}).get("message") or f"Stripe answered {status}."
        log.warning("stripe %s %s: %s %s", method, path, status, msg)
        raise BillingError(msg, 404 if status == 404 else 502)
    return out


def _ts(v) -> datetime | None:
    return datetime.utcfromtimestamp(int(v)) if v else None


def _iso(d: datetime | None) -> str | None:
    return d.isoformat() + "Z" if d else None


def _row(db: Session, store: Store) -> Subscription:
    sub = subscription(db, store)
    if sub is None:
        sub = Subscription(store_id=store.id)
        db.add(sub)
        db.flush()              # so the next lookup finds it (sessions don't autoflush)
    return sub


def save_subscription(db: Session, store: Store, data: dict):
    """Keep what Stripe says about this shop's subscription."""
    sub = _row(db, store)
    items = (data.get("items") or {}).get("data") or []
    item = items[0] if items else {}
    sub.subscription_id = data.get("id")
    sub.customer_id = data.get("customer") if isinstance(data.get("customer"), str) else sub.customer_id
    sub.status = data.get("status")
    sub.item_id = item.get("id")
    sub.quantity = item.get("quantity")
    # Newer API versions keep the period on the item, older ones on the subscription.
    sub.current_period_end = _ts(item.get("current_period_end") or data.get("current_period_end"))
    sub.cancel_at_period_end = bool(data.get("cancel_at_period_end") or data.get("cancel_at"))
    sub.updated_at = datetime.utcnow()


def refresh(db: Session, store: Store, subscription_id: str):
    save_subscription(db, store, _call("GET", f"/v1/subscriptions/{subscription_id}"))


def checkout_url(db: Session, store: Store, owner: User, base: str) -> str:
    """A Stripe Checkout page for Pro, for this shop's number of locations.
    What's left of the free trial carries over (Stripe wants a trial end at
    least two days off, so a shorter rest starts billing now)."""
    sub = subscription(db, store)
    data = {
        "mode": "subscription",
        "line_items": [{"price": os.environ["STRIPE_PRICE_ID"], "quantity": locations(db, store)}],
        "client_reference_id": str(store.id),
        "success_url": f"{base}/app/plan?checkout={{CHECKOUT_SESSION_ID}}",
        "cancel_url": f"{base}/app/plan",
        "allow_promotion_codes": True,
        "subscription_data": {"metadata": {"store_id": str(store.id)}},
        "metadata": {"store_id": str(store.id)},
    }
    if sub and sub.customer_id:
        data["customer"] = sub.customer_id
    else:
        data["customer_email"] = owner.email
    if store.trial_ends_at and store.trial_ends_at > datetime.utcnow() + timedelta(hours=49) and not store.plan_comp:
        data["subscription_data"]["trial_end"] = int((store.trial_ends_at - datetime(1970, 1, 1)).total_seconds())
    return _call("POST", "/v1/checkout/sessions", data)["url"]


def finish_checkout(db: Session, store: Store, session_id: str):
    """The owner is back from Checkout: take the subscription straight
    away rather than waiting for the webhook."""
    cs = _call("GET", f"/v1/checkout/sessions/{urllib.parse.quote(session_id, safe='')}")
    if cs.get("client_reference_id") != str(store.id):
        raise BillingError("That checkout isn't this shop's.", 404)
    if cs.get("customer"):
        _row(db, store).customer_id = cs["customer"]
    if cs.get("subscription"):
        refresh(db, store, cs["subscription"])


def portal_url(db: Session, store: Store, base: str) -> str:
    sub = subscription(db, store)
    if not (sub and sub.customer_id):
        raise BillingError("There's no subscription to manage yet.", 409)
    return _call("POST", "/v1/billing_portal/sessions",
                 {"customer": sub.customer_id, "return_url": f"{base}/app/plan"})["url"]


def sync_quantity(db: Session, store: Store):
    """After a location is added or removed: bill for the new number. A
    failure is logged and tried again the next time the Plan page loads."""
    sub = subscription(db, store)
    want = locations(db, store)
    if not (configured() and sub and sub.item_id and sub.status in PRO_STATUSES) or sub.quantity == want:
        return
    try:
        _call("POST", f"/v1/subscription_items/{sub.item_id}",
              {"quantity": want, "proration_behavior": "create_prorations"})
        sub.quantity = want
        db.commit()
    except BillingError as e:
        log.warning("couldn't set %s locations for store %s: %s", want, store.id, e)


def cancel_now(db: Session, store: Store):
    """The shop is being deleted: stop billing it."""
    sub = subscription(db, store)
    if configured() and sub and sub.subscription_id and sub.status not in ("canceled", "incomplete_expired"):
        _call("DELETE", f"/v1/subscriptions/{sub.subscription_id}")


# ── The webhook ──────────────────────────────────────────────────────────

def verify_event(payload: bytes, header: str, now: float | None = None) -> dict | None:
    """Stripe signs `t.payload` with the endpoint's secret (HMAC-SHA256)."""
    secret = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
    parts = {}
    for piece in (header or "").split(","):
        k, _, v = piece.strip().partition("=")
        parts.setdefault(k, []).append(v)
    try:
        t = int(parts.get("t", [""])[0])
    except ValueError:
        return None
    if abs((now or time.time()) - t) > WEBHOOK_TOLERANCE:
        return None
    want = hmac.new(secret.encode(), f"{t}.".encode() + payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(want, v) for v in parts.get("v1", [])):
        return None
    try:
        return json.loads(payload)
    except ValueError:
        return None


def _store_for(db: Session, obj: dict) -> Store | None:
    sid = (obj.get("metadata") or {}).get("store_id") or obj.get("client_reference_id")
    if sid and str(sid).isdigit():
        store = db.get(Store, int(sid))
        if store is not None:
            return store
    customer = obj.get("customer")
    if customer:
        sub = db.query(Subscription).filter(Subscription.customer_id == customer).first()
        if sub:
            return db.get(Store, sub.store_id)
    return None


def handle_event(db: Session, event: dict):
    kind = event.get("type", "")
    obj = (event.get("data") or {}).get("object") or {}
    if kind == "checkout.session.completed":
        store = _store_for(db, obj)
        if store and obj.get("subscription"):
            if obj.get("customer"):
                _row(db, store).customer_id = obj["customer"]
            refresh(db, store, obj["subscription"])
    elif kind.startswith("customer.subscription."):
        store = _store_for(db, obj)
        if store:
            refresh(db, store, obj["id"])
    elif kind.startswith("invoice."):
        sub_id = obj.get("subscription") or ((obj.get("parent") or {}).get("subscription_details") or {}).get("subscription")
        row = db.query(Subscription).filter(Subscription.subscription_id == sub_id).first() if sub_id else None
        if row:
            refresh(db, db.get(Store, row.store_id), sub_id)
    db.commit()


# ── Pro at no charge, by hand ────────────────────────────────────────────

def _comp_cli(argv):
    from app.db import SessionLocal
    if len(argv) != 3 or argv[0] != "comp" or argv[2] not in ("on", "off"):
        print("usage: python -m app.billing comp <owner email> on|off")
        return 2
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == argv[1].strip().lower()).first()
        if user is None:
            print("No account with that email.")
            return 1
        user.store.plan_comp = argv[2] == "on"
        db.commit()
        print(f"{user.store.name}: Pro at no charge {'on' if user.store.plan_comp else 'off'}.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(_comp_cli(sys.argv[1:]))
