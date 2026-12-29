"""The app: API routes, security headers, and the built React app.

Framing: every page refuses to be shown inside another site, except
/embed/*, the website menu that shops paste into their own pages. The API
has no CORS opening at all; the embed reads it from its own origin, inside
its iframe.
"""
import os
import re

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response

from app import access, alerts, backups, billing, instagram, sample, square
from app.locations import ensure_locations
from app.db import SessionLocal
from app.db import Base, engine
from app.media import media_path
from app.migrate import add_missing_columns
from app.routers import (account, accounts, billing_routes, brand, instagram_routes, locations, menu_edit, public, screens,
                         square_routes, staff, team, tv)

STATIC_DIR = os.environ.get("STATIC_DIR", os.path.join(os.path.dirname(__file__), "..", "static"))

_CSP = ("default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
        "font-src 'self' data:; script-src 'self'; connect-src 'self'; object-src 'none'; "
        "base-uri 'self'; form-action 'self'; frame-ancestors 'none'")
_EMBED_CSP = _CSP.replace("frame-ancestors 'none'", "frame-ancestors *")
_MEDIA_NAME = re.compile(r"^[A-Za-z0-9_-]{16,40}\.(jpg|png|mp4)$")
_RANGE = re.compile(r"^bytes=(\d*)-(\d*)$")


def _video(path: str, range_header: str | None, headers: dict):
    """An MP4, with byte ranges: browsers seek and stream video by asking
    for pieces, and Safari won't play one at all without them."""
    size = os.path.getsize(path)
    m = _RANGE.match(range_header or "")
    if not m or (not m.group(1) and not m.group(2)):
        return FileResponse(path, media_type="video/mp4", headers={**headers, "Accept-Ranges": "bytes"})
    if m.group(1):
        start = int(m.group(1))
        end = min(int(m.group(2)) if m.group(2) else size - 1, size - 1)
    else:                                   # bytes=-500: the last 500
        start, end = max(size - int(m.group(2)), 0), size - 1
    if start > end or start >= size:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
    with open(path, "rb") as f:
        f.seek(start)
        chunk = f.read(end - start + 1)
    return Response(chunk, status_code=206, media_type="video/mp4",
                    headers={**headers, "Accept-Ranges": "bytes", "Content-Range": f"bytes {start}-{end}/{size}"})


def create_app() -> FastAPI:
    Base.metadata.create_all(bind=engine)
    add_missing_columns(engine)
    sample.ensure_sample_store()
    ensure_locations()
    billing.ensure_plans(SessionLocal)
    app = FastAPI(title="Menu Control", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    if os.environ.get("NIGHTLY_BACKUPS") == "1":
        backups.start_nightly()
    if square.configured() and os.environ.get("SQUARE_POLL", "1") == "1":
        square.start_poller(SessionLocal)
    if instagram.configured():
        instagram.start_refresher(SessionLocal)
    if os.environ.get("SCREEN_ALERTS") == "1":
        alerts.start_watcher(SessionLocal)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        embed = request.url.path.startswith("/embed/")
        response.headers["Content-Security-Policy"] = _EMBED_CSP if embed else _CSP
        if not embed:
            response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        # While the site is private (app/access.py), ask search engines to
        # leave it out. A shop's own menu pages are theirs and stay as they were.
        if access.private() and not request.url.path.startswith(("/m/", "/embed/")):
            response.headers["X-Robots-Tag"] = "noindex, nofollow"
        if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https":
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    @app.get("/api/health")
    def health():
        return {"ok": True}

    app.include_router(accounts.router)
    app.include_router(menu_edit.router)
    app.include_router(public.router)
    app.include_router(screens.router)
    app.include_router(tv.router)
    app.include_router(staff.router)
    app.include_router(brand.router)
    app.include_router(account.router)
    app.include_router(square_routes.router)
    app.include_router(instagram_routes.router)
    app.include_router(team.router)
    app.include_router(locations.router)
    app.include_router(billing_routes.router)

    @app.get("/media/{filename}")
    def media(filename: str, request: Request):
        # Names are ours (random, from media.store_image); anything else is
        # refused before it gets near the filesystem.
        if not _MEDIA_NAME.match(filename) or not os.path.isfile(media_path(filename)):
            return JSONResponse({"detail": "Not found."}, status_code=404)
        cache = {"Cache-Control": "public, max-age=31536000, immutable"}
        if filename.endswith(".mp4"):
            return _video(media_path(filename), request.headers.get("range"), cache)
        return FileResponse(media_path(filename), headers=cache)

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PATCH", "PUT", "DELETE"])
    def api_not_found(rest: str):
        return JSONResponse({"detail": "Not found."}, status_code=404)

    # The React app: real files as they are, every other path gets
    # index.html so client-side routes survive a reload.
    @app.get("/{path:path}")
    def spa(path: str, request: Request):
        root = os.path.abspath(STATIC_DIR)
        candidate = os.path.abspath(os.path.join(root, path))
        if path and candidate.startswith(root + os.sep) and os.path.isfile(candidate):
            # The files of the pages that describe the product, while the
            # site is private: only for a browser that has given the code,
            # and never kept by anything in between.
            gated = access.private() and access.protected_file(path)
            if gated and access.locked(request):
                return JSONResponse({"detail": "This page is private."}, status_code=403,
                                    headers={"Cache-Control": "no-store"})
            # Built files carry a content hash in their names, so they can
            # be kept forever; everything else is checked each time.
            if gated:
                cache = "private, no-cache"
            else:
                cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
            return FileResponse(candidate, headers={"Cache-Control": cache})
        index = os.path.join(root, "index.html")
        if os.path.isfile(index):
            return FileResponse(index, headers={"Cache-Control": "no-cache"})
        return JSONResponse({"detail": "The web app hasn't been built."}, status_code=404)

    return app


app = create_app()
