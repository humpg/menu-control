"""A demo of the software, not a service.

With DEMO_SITE=1 a hosted copy shows what Menu Control does and where to
get the code, and takes on no new shops:

- The front page says it is a demo of free, open-source software and links
  to the code, in place of the sign-up buttons and the plans
  (frontend src/pages/Landing.jsx).
- Sign-up is shut, here and on the pages: nobody can start a new shop, with
  or without a sign-up code.
- The terms and the privacy policy of a hosted service aren't shown: there
  is no service to agree to.

What stays as it was: the live demo and its made-up shops, sign-in for the
accounts that already exist, and a shop's own team joining by the owner's
invitation.

A shop's own copy (ONE_SHOP=1, app/oneshop.py) has no front page and its
first visitor has to be able to set it up, so the switch does nothing there.
"""
import os

from app import oneshop


def on() -> bool:
    return os.environ.get("DEMO_SITE") == "1" and not oneshop.on()
