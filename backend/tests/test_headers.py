def test_only_embed_pages_can_be_framed(client):
    for path in ("/", "/app", "/login", "/api/health", "/api/templates"):
        r = client.get(path)
        assert r.headers["x-frame-options"] == "DENY", path
        assert "frame-ancestors 'none'" in r.headers["content-security-policy"], path
    r = client.get("/embed/menu")
    assert "x-frame-options" not in r.headers
    assert "frame-ancestors *" in r.headers["content-security-policy"]


def test_no_cors_opening(client):
    r = client.get("/api/public/menu/anything", headers={"Origin": "https://evil.test"})
    assert "access-control-allow-origin" not in r.headers
    r = client.options("/api/menu", headers={"Origin": "https://evil.test", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in r.headers


def test_unknown_api_paths_are_json_404s_not_the_web_app(client):
    r = client.get("/api/nope")
    assert r.status_code == 404 and r.json()["detail"] == "Not found."


def test_static_paths_cannot_escape_the_build_folder(client):
    for path in ("/../app/main.py", "/%2e%2e/app/main.py", "/..%2fapp%2fmain.py"):
        r = client.get(path)
        assert b"create_app" not in r.content, path


def test_the_website_menu_can_be_framed_but_its_own_page_cannot(client):
    r = client.get("/embed/menu/abc123")
    assert "x-frame-options" not in r.headers and "frame-ancestors *" in r.headers["content-security-policy"]
    # The stand-alone menu page and the TV are ordinary pages: no framing.
    for path in ("/m/abc123", "/tv", "/embed.js"):
        r = client.get(path)
        assert r.headers["x-frame-options"] == "DENY", path


def test_embed_loader_is_served_as_javascript(client):
    r = client.get("/embed.js")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]
    assert b"menuboard-embed" in r.content


def test_public_menu_carries_what_the_website_needs(client):
    from conftest import sign_up
    out = sign_up(client, template="bakery")
    body = client.get(f"/api/public/menu/{out['store']['public_id']}").json()
    item = body["sections"][1]["items"][1]          # Almond Croissant
    assert item["allergens"] == ["milk", "wheat", "tree_nuts", "eggs"]
    assert body["allergen_labels"]["tree_nuts"] == "Tree nuts"
    assert set(body["store"]) == {"name", "theme", "logo", "sold_out_display", "alt_language"}   # nothing private
