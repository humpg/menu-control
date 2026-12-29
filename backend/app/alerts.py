"""Telling the owner when a screen goes dark.

A screen that has been showing the menu (seen in the last day) but hasn't
checked in for ten minutes is marked offline once, and everyone on the
shop's team gets one email, if email is set up (app/mailer.py). The dashboard
shows a banner from `Screen.offline_since` either way. The mark clears the
moment the screen checks in again (routers/tv.py), so the next outage
alerts again.

Screens switched off every night would alert every night, so each screen
has `alerts` the owner can turn off.
"""
import logging
import os
import threading
import time
from datetime import timedelta, timezone
from zoneinfo import ZoneInfo

from app import mailer, schedule
from app.models import Screen, Store, User

log = logging.getLogger("menucontrol.alerts")

OFFLINE_AFTER = timedelta(minutes=10)
FORGET_AFTER = timedelta(hours=24)          # dark for a day: not "just went offline"
TICK_SECONDS = 60


def _now():
    return schedule.utcnow().replace(tzinfo=None)


def check_screens(db) -> list[Screen]:
    """Mark screens that just went offline and send their alerts. Returns
    the screens newly marked."""
    now = _now()
    newly = []
    q = db.query(Screen).filter(Screen.alerts.is_(True), Screen.offline_since.is_(None),
                                Screen.last_seen_at.isnot(None),
                                Screen.last_seen_at < now - OFFLINE_AFTER,
                                Screen.last_seen_at > now - FORGET_AFTER)
    from app import billing
    pro = {}
    for screen in q.all():
        if screen.store_id not in pro:
            pro[screen.store_id] = billing.is_pro(db, db.get(Store, screen.store_id))
        if not pro[screen.store_id]:
            continue                            # offline alerts are part of Pro
        screen.offline_since = screen.last_seen_at
        newly.append(screen)
    db.commit()
    for screen in newly:
        _email(db, screen)
    return newly


def _email(db, screen: Screen):
    store = db.get(Store, screen.store_id)
    since = screen.offline_since.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(store.timezone)).strftime("%-I:%M %p")
    # With no address set there is no link to give, so name the page instead.
    base = (os.environ.get("PUBLIC_URL") or "").rstrip("/")
    where = f"{base}/app/screens/{screen.id}" if base else "the Screens page of your dashboard"
    text = (f"{screen.name} at {store.name} stopped showing your menu at {since}.\n\n"
            "Check that the TV is on and connected to the Wi-Fi. When it checks in again, this clears by itself.\n\n"
            f"Screen settings, including turning these emails off: {where}\n")
    for user in db.query(User).filter(User.store_id == store.id):
        try:
            mailer.send(user.email, f"{screen.name} is offline", text)
        except Exception:                       # an alert must never take the watcher down
            log.exception("offline alert email failed")


def _loop(session_factory):
    while True:
        time.sleep(TICK_SECONDS)
        db = session_factory()
        try:
            check_screens(db)
        except Exception:
            log.exception("screen check failed")
        finally:
            db.close()


def start_watcher(session_factory):
    threading.Thread(target=_loop, args=(session_factory,), daemon=True, name="screen-alerts").start()
