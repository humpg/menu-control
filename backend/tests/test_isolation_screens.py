"""Store A, signed in, tries every screen, slide and upload route with
store B's ids. Each must answer 404 and leave B's TV feed unchanged."""
from conftest import auth, pair_tv, png_bytes


def test_screen_routes_refuse_another_stores_ids(client, two_stores):
    a, b = two_stores
    hb, ha = auth(b["token"]), auth(a["token"])
    b_screen, b_token = pair_tv(client, b)
    up = client.post("/api/uploads", headers=hb, files={"file": ("p.png", png_bytes(), "image/png")}).json()
    slide = client.post(f"/api/screens/{b_screen['id']}/slides", headers=hb, json={"kind": "image", "upload_id": up["id"]}).json()
    before = client.get(f"/api/tv/screen/{b_token}").json()

    a_screen, _ = pair_tv(client, a, "A's TV")
    a_up = client.post("/api/uploads", headers=ha, files={"file": ("p.png", png_bytes(), "image/png")}).json()
    b_section = client.get("/api/menu", headers=hb).json()["sections"][0]["id"]

    attempts = [
        ("patch", f"/api/screens/{b_screen['id']}", {"name": "Mine"}),
        ("delete", f"/api/screens/{b_screen['id']}", None),
        ("post", f"/api/screens/{b_screen['id']}/new-link", None),
        ("get", f"/api/screens/{b_screen['id']}/preview", None),
        ("get", f"/api/screens/{b_screen['id']}/slides", None),
        ("post", f"/api/screens/{b_screen['id']}/slides", {"title": "Planted"}),
        ("post", f"/api/screens/{b_screen['id']}/slides/order", {"ids": [slide["id"]]}),
        ("patch", f"/api/slides/{slide['id']}", {"title": "Mine"}),
        ("delete", f"/api/slides/{slide['id']}", None),
        ("delete", f"/api/uploads/{up['id']}", None),
        # A's own screen and slide, pointed at B's things.
        ("patch", f"/api/screens/{a_screen['id']}", {"section_ids": [b_section]}),
        ("post", f"/api/screens/{a_screen['id']}/slides", {"kind": "image", "upload_id": up["id"]}),
    ]
    for method, path, body in attempts:
        kwargs = {"headers": ha}
        if body is not None:
            kwargs["json"] = body
        r = getattr(client, method)(path, **kwargs)
        assert r.status_code == 404, (method, path, r.status_code, r.text)

    assert [s["id"] for s in client.get("/api/screens", headers=ha).json()] == [a_screen["id"]]
    assert client.get(f"/api/tv/screen/{b_token}").json() == before
    assert a_up["id"] != up["id"]
