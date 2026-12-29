"""Sending email (password reset, for now) through Resend's HTTP API.

Off until RESEND_API_KEY and EMAIL_FROM are set: `send()` then returns
False and the caller tells the person to ask for help instead of claiming
an email is on its way. In development (MAIL_LOG=1) the message is printed
instead, so the reset flow can be tried end to end without an account.
"""
import json
import logging
import os
import urllib.error
import urllib.request

log = logging.getLogger("menuboard.mail")
RESEND_URL = "https://api.resend.com/emails"


def configured() -> bool:
    return bool(os.environ.get("RESEND_API_KEY") and os.environ.get("EMAIL_FROM")) or os.environ.get("MAIL_LOG") == "1"


def _post(payload: dict, key: str) -> int:
    req = urllib.request.Request(RESEND_URL, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                          "User-Agent": "menuboard-mailer"})
    with urllib.request.urlopen(req, timeout=10) as res:
        return res.status


def send(to: str, subject: str, text: str) -> bool:
    """True if the message was handed to the provider (or printed in dev)."""
    if os.environ.get("MAIL_LOG") == "1":
        print(f"[mail] to={to} subject={subject!r}\n{text}", flush=True)
        return True
    key, sender = os.environ.get("RESEND_API_KEY"), os.environ.get("EMAIL_FROM")
    if not (key and sender):
        return False
    try:
        status = _post({"from": sender, "to": [to], "subject": subject, "text": text}, key)
        return 200 <= status < 300
    except (urllib.error.URLError, TimeoutError, OSError):
        log.exception("Email to the provider failed")
        return False
