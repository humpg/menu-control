import io

from PIL import Image

from conftest import auth, pair_tv, png_bytes, sign_up


def _upload(client, h, data, name="pic.png"):
    return client.post("/api/uploads", headers=h, files={"file": (name, data, "application/octet-stream")})


def test_upload_is_re_encoded_and_served(client):
    owner = sign_up(client)
    h = auth(owner["token"])
    r = _upload(client, h, png_bytes(fmt="JPEG"))
    assert r.status_code == 200, r.text
    url = r.json()["url"]
    assert url.endswith(".jpg")
    got = client.get(url)
    assert got.status_code == 200 and "immutable" in got.headers["cache-control"]
    assert Image.open(io.BytesIO(got.content)).size == (64, 40)


def test_transparency_kept_as_png(client):
    h = auth(sign_up(client)["token"])
    r = _upload(client, h, png_bytes(mode="RGBA", color=(0, 0, 0, 0)))
    assert r.json()["url"].endswith(".png")


def test_location_data_is_stripped(client):
    h = auth(sign_up(client)["token"])
    exif = Image.Exif()
    exif[0x8825] = {2: (40.0, 26.0, 46.0)}   # a GPS block
    exif[0x010F] = "PhoneMaker"
    r = _upload(client, h, png_bytes(fmt="JPEG", exif=exif.tobytes()))
    got = Image.open(io.BytesIO(client.get(r.json()["url"]).content))
    assert not dict(got.getexif())


def test_large_images_are_scaled_down(client):
    h = auth(sign_up(client)["token"])
    r = _upload(client, h, png_bytes(size=(4000, 1000)))
    assert (r.json()["width"], r.json()["height"]) == (2560, 640)


def test_non_images_and_disguised_files_are_refused(client):
    h = auth(sign_up(client)["token"])
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    for data, name in ((b"not an image", "x.png"), (svg, "x.svg"), (b"GIF89a" + b"\x00" * 20, "x.gif"),
                       (b"<html><script>alert(1)</script></html>", "x.jpg")):
        assert _upload(client, h, data, name).status_code == 400, name


def test_too_large_and_too_many_pixels_are_refused(client):
    h = auth(sign_up(client)["token"])
    assert _upload(client, h, b"\x89PNG" + b"\x00" * (12 * 1024 * 1024 + 10)).status_code == 400
    bomb = png_bytes(size=(8000, 6000), mode="L", color=0)   # 48 MP of one colour compresses tiny
    assert len(bomb) < 1_000_000
    assert _upload(client, h, bomb).status_code == 400


def test_media_route_refuses_anything_but_our_filenames(client):
    for path in ("/media/../app/main.py", "/media/%2e%2e%2fapp%2fmain.py", "/media/x.svg", "/media/short.jpg"):
        r = client.get(path)
        # "/media/../x" is normalized to "/x" before it arrives, and gets
        # the web app; what matters is that no file outside media/ is sent.
        assert b"create_app" not in r.content, path
        assert r.status_code == 404 or r.headers["content-type"].startswith("text/html"), path


def test_image_slide_shows_the_upload(client):
    owner = sign_up(client)
    h = auth(owner["token"])
    screen, token = pair_tv(client, owner)
    up = _upload(client, h, png_bytes()).json()
    r = client.post(f"/api/screens/{screen['id']}/slides", headers=h, json={"kind": "image", "upload_id": up["id"]})
    assert r.status_code == 200
    slides = client.get(f"/api/tv/screen/{token}").json()["slides"]
    assert slides[0]["image"] == up["url"]
    # In use, so it can't be deleted from under the slide.
    assert client.delete(f"/api/uploads/{up['id']}", headers=h).status_code == 400
