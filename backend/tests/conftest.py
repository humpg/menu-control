# DATABASE_URL must be set before anything imports app.*: app.db builds
# its engine at import time, and without it the tests would write to the
# real data/ database.
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="menuboard-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(_TMP, 'test.db')}"
os.environ["DATA_DIR"] = _TMP

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.auth import login_limiter, signup_limiter  # noqa: E402
from app.access import access_limiter  # noqa: E402
from app.routers.screens import claim_limiter  # noqa: E402
from app.routers.tv import pair_start_limiter  # noqa: E402
from app.routers.staff import unlock_limiter, unlock_link_limiter  # noqa: E402
from app.routers.account import forgot_limiter, reset_limiter  # noqa: E402
from app.routers.team import join_limiter  # noqa: E402
from app.routers.staff import add_limiter  # noqa: E402
from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    login_limiter.reset()
    signup_limiter.reset()
    claim_limiter.reset()
    pair_start_limiter.reset()
    unlock_limiter.reset()
    unlock_link_limiter.reset()
    forgot_limiter.reset()
    reset_limiter.reset()
    join_limiter.reset()
    add_limiter.reset()
    access_limiter.reset()
    yield


@pytest.fixture
def client():
    return TestClient(app)


def sign_up(client, email="owner@a.test", store_name="Shop A", template="ice_cream", password="correct horse 1"):
    r = client.post("/api/signup", json={"email": email, "password": password,
                                         "store_name": store_name, "template": template})
    assert r.status_code == 200, r.text
    return r.json()


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def two_stores(client):
    a = sign_up(client, "owner@a.test", "Shop A", "ice_cream")
    b = sign_up(client, "owner@b.test", "Shop B", "coffee")
    return a, b


def pair_tv(client, owner, name="Front counter"):
    """Run the whole pairing handshake; returns (screen, tv_token)."""
    start = client.post("/api/tv/pair").json()
    r = client.post("/api/screens/pair", headers=auth(owner["token"]), json={"code": start["code"], "name": name})
    assert r.status_code == 200, r.text
    status = client.post("/api/tv/pair/status", json={"secret": start["secret"]}).json()
    assert status["status"] == "paired"
    return r.json(), status["token"]


def png_bytes(size=(64, 40), color=(200, 30, 30), mode="RGB", fmt="PNG", exif=None):
    import io
    from PIL import Image
    img = Image.new(mode, size, color)
    out = io.BytesIO()
    kwargs = {"exif": exif} if exif is not None else {}
    img.save(out, fmt, **kwargs)
    return out.getvalue()
