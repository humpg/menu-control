"""Keeping the public pages private.

While SITE_ACCESS_CODE is set, the pages that describe the product (the
front page, /square, the terms and the privacy policy) open only in a
browser that has typed the code, or one where a shop is signed in.
Everything a shop already uses stays open: sign-in and the dashboard,
paired screens, website and QR menus, staff phones, and the API they call.

The lock is on the server, not only on the page: the built files for those
pages (PROTECTED, by the name the build gives each page's file) are refused
without the cookie, so the words can't be read out of the bundle either.
The cookie holds an HMAC of the code, so changing the code locks every
browser again. Unset SITE_ACCESS_CODE and the site is public.

It does not undo what was public before it was set: pages already read,
cached or indexed elsewhere are out of its reach.
"""
import hashlib
import hmac
import os

from fastapi import Request, Response

from app.auth import RateLimiter

COOKIE = "mb_access"
COOKIE_DAYS = 30
# The build names each page's file after its source file (Landing.jsx →
# assets/Landing-<hash>.js). A page put behind PrivateGate in the
# frontend's App.jsx must be listed here too, or only its door is locked.
PROTECTED = ("Landing-", "ForSquare-", "LiveDemo-", "Legal-")

access_limiter = RateLimiter(limit=10, window=15 * 60)


def code() -> str:
    return (os.environ.get("SITE_ACCESS_CODE") or "").strip()


def private() -> bool:
    return bool(code())


def _token(c: str) -> str:
    return hmac.new(c.encode(), b"menuboard site access v1", hashlib.sha256).hexdigest()


def locked(request: Request) -> bool:
    """Whether this browser still has to give the code."""
    c = code()
    if not c:
        return False
    got = request.cookies.get(COOKIE) or ""
    return not hmac.compare_digest(got.encode(), _token(c).encode())


def right(given: str) -> bool:
    c = code()
    return bool(c) and hmac.compare_digest((given or "").strip().encode(), c.encode())


def unlock(request: Request, response: Response) -> None:
    https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(COOKIE, _token(code()), max_age=COOKIE_DAYS * 86400, httponly=True, samesite="lax",
                        secure=https, path="/")


def protected_file(path: str) -> bool:
    return path.startswith("assets/") and os.path.basename(path).startswith(PROTECTED)
