"""One shop on its own computer.

With ONE_SHOP=1 the app serves a single shop from a device the shop owns
(a Raspberry Pi behind the counter), with no outside service:

- The first visit sets the shop up: whoever opens it first makes the one
  shop and becomes its owner. After that sign-up is shut, and more people
  join by the owner's invitation (routers/team.py), as on the hosted site.
- No sign-up code, and no plans: billing is off without the Stripe
  settings, which already makes every feature available.
- No front page selling the product, no terms or privacy policy of a
  hosted service: those addresses go to the shop's setup or its sign-in.
- No email is needed: a forgotten password is reset on the device itself,
  with `python -m app.resetlink <email>`.

Everything else is the same code the hosted site runs, so a fix made for
one is a fix for both.
"""
import os

from sqlalchemy.orm import Session

from app.models import User


def on() -> bool:
    return os.environ.get("ONE_SHOP") == "1"


def needs_setup(db: Session) -> bool:
    """In one-shop mode, and nobody has set the shop up yet. Counted by
    people, not shops: the sample shops have no owner."""
    return on() and db.query(User).first() is None
