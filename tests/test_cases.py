"""Posting a case, finding it again, and the search that maps Hindi words."""

from io import BytesIO

from PIL import Image

from app.db import engine
from sqlmodel import Session


def sample_photo(colour=(250, 250, 250)) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (400, 300), colour).save(buffer, format="JPEG")
    return buffer.getvalue()


def post_case(client, **overrides):
    data = {
        "name": "Billu",
        "species": "cat",
        "colour": "white",
        "pattern": "solid",
        "area": "Bandra West",
        "description": "white, blue collar, answers to his name",
        "reporter_name": "Ikrama",
        "reporter_phone": "9876543210",
    }
    data.update(overrides)
    files = {"photo": ("billu.jpg", sample_photo(), "image/jpeg")}
    return client.post("/cases", data=data, files=files, follow_redirects=False)


def test_posting_a_case_lands_on_the_private_page(client):
    response = post_case(client)
    assert response.status_code == 303
    assert "/c/" in response.headers["location"]

    private = client.get(response.headers["location"])
    assert private.status_code == 200
    assert "Billu" in private.text
    assert "This is your private page" in private.text


def test_the_case_appears_on_the_board_with_its_code(client):
    post_case(client)
    board = client.get("/")
    assert board.status_code == 200
    assert "BAN-001" in board.text
    assert "Billu" in board.text


def test_search_finds_a_white_cat_typed_in_hindi(client):
    post_case(client)
    found = client.get("/?q=safed+billi")
    assert "BAN-001" in found.text


def test_a_case_saved_as_safed_billi_is_found_by_a_devanagari_query(client):
    """The end to end version of the normaliser test: type Devanagari, find it.

    The dog is there so the test cannot pass by accident: a query that turned
    into no search words at all would return every case on the board.
    """
    post_case(client, description="safed billi, blue collar")
    post_case(client, name="Sheru", species="dog", colour="black", area="Juhu")
    found = client.get("/?q=सफ़ेद+बिल्ली")
    assert "BAN-001" in found.text
    assert "Sheru" not in found.text


def test_a_case_saved_in_devanagari_is_found_by_a_romanised_query(client):
    """The other direction: the name is stored as Devanagari, the search is Latin."""
    post_case(client, name="बिल्लू")
    post_case(client, name="Sheru", species="dog", colour="black", area="Juhu")
    found = client.get("/?q=billu")
    assert "BAN-001" in found.text
    assert "Sheru" not in found.text


def test_an_oversized_photo_is_refused_with_a_message_not_a_crash(client):
    import struct
    import zlib

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    huge = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 9000, 9000, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", b"")
        + chunk(b"IEND", b"")
    )
    response = client.post(
        "/cases",
        data={"name": "Billu", "species": "cat", "colour": "white", "area": "Juhu"},
        files={"photo": ("huge.png", huge, "image/png")},
        follow_redirects=False,
    )
    assert response.status_code == 400
    assert "too big" in response.text


def test_search_for_a_dog_does_not_return_a_cat(client):
    post_case(client)
    found = client.get("/?q=kutta")
    assert "BAN-001" not in found.text


def test_species_filter_works(client):
    post_case(client)
    assert "BAN-001" in client.get("/?species=cat").text
    assert "BAN-001" not in client.get("/?species=dog").text


def test_a_case_without_a_name_is_refused_with_a_message(client):
    response = post_case(client, name="")
    assert response.status_code == 400
    assert "name you will recognise" in response.text


def test_an_area_outside_the_list_is_refused(client):
    response = post_case(client, area="Somewhere Else")
    assert response.status_code == 400
    assert "area from the list" in response.text


def test_a_file_that_is_not_a_photo_is_refused(client):
    files = {"photo": ("notes.txt", b"this is not a photo", "text/plain")}
    data = {"name": "Billu", "species": "cat", "colour": "white", "area": "Juhu"}
    response = client.post("/cases", data=data, files=files, follow_redirects=False)
    assert response.status_code == 400
    assert "not a photo" in response.text


def test_codes_count_up_per_area(client):
    post_case(client)
    post_case(client, name="Kalu", colour="black")
    board = client.get("/").text
    assert "BAN-001" in board and "BAN-002" in board


def test_health_still_works(client):
    assert client.get("/health").json() == {"status": "ok"}
