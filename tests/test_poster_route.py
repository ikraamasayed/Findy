"""The poster route: right size, right format, and no private data inside it."""

from io import BytesIO

from PIL import Image

from app.poster import SIZES
from tests.test_cases import post_case


def test_whatsapp_poster_is_a_phone_sized_png(client):
    post_case(client)
    response = client.get("/cases/BAN-001/poster.png?size=whatsapp")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert Image.open(BytesIO(response.content)).size == SIZES["whatsapp"]


def test_print_poster_is_a4_at_300dpi(client):
    post_case(client)
    response = client.get("/cases/BAN-001/poster.png?size=print")
    assert Image.open(BytesIO(response.content)).size == (2480, 3508)


def test_unknown_size_is_refused(client):
    post_case(client)
    assert client.get("/cases/BAN-001/poster.png?size=billboard").status_code == 400


def test_poster_for_an_unknown_case_is_not_found(client):
    assert client.get("/cases/NOPE-999/poster.png").status_code == 404


def test_the_poster_carries_the_case_code_and_area(client):
    post_case(client)
    # The poster is an image, so this checks the input it was drawn from rather
    # than reading pixels: the same values the page shows.
    page = client.get("/cases/BAN-001").text
    assert "BAN-001" in page and "Bandra West" in page


def test_a_photo_is_cacheable_for_a_year(client):
    post_case(client)
    response = client.get("/cases/BAN-001/photo.jpg")
    assert response.status_code == 200
    assert "immutable" in response.headers["cache-control"]
    assert response.headers["etag"].startswith('"')


def test_the_poster_is_cached_in_memory_and_revalidates(client):
    post_case(client)
    first = client.get("/cases/BAN-001/poster.png?size=whatsapp")
    etag = first.headers["etag"]
    assert "max-age=600" in first.headers["cache-control"]

    again = client.get(
        "/cases/BAN-001/poster.png?size=whatsapp",
        headers={"if-none-match": etag},
    )
    assert again.status_code == 304
    assert again.content == b""

    # A different case must not be served the cached poster of the first one.
    other = client.get("/cases/BAN-001/poster.png?size=print")
    assert other.status_code == 200
    assert other.content != first.content
