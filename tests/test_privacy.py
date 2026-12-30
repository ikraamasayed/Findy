"""The privacy rule: a public page never shows the exact place, the token or a phone number."""

from datetime import datetime

from sqlmodel import Session

from app import board
from app.db import engine
from tests.test_cases import post_case


def _case_with_private_details():
    with Session(engine) as session:
        return board.create_case(
            session,
            name="Billu",
            species="cat",
            colour="white",
            pattern="solid",
            area="Bandra West",
            description="white with a blue collar",
            reporter_name="Ikrama",
            reporter_phone="9876543210",
            lat=19.0596,
            lon=72.8295,
            last_seen_at=datetime(2026, 12, 29, 18, 0),
        )


def test_public_page_hides_phone_token_and_coordinates(client):
    case = _case_with_private_details()
    page = client.get(f"/cases/{case.code}")

    assert page.status_code == 200
    assert "Billu" in page.text
    assert "9876543210" not in page.text          # the reporter's phone
    assert case.contact_token not in page.text    # the private link
    assert "19.0596" not in page.text             # the exact latitude
    assert "72.8295" not in page.text             # the exact longitude


def test_public_page_shows_the_area_not_the_point(client):
    case = _case_with_private_details()
    page = client.get(f"/cases/{case.code}")
    assert "Bandra West" in page.text


def test_private_page_does_show_the_token(client):
    case = _case_with_private_details()
    page = client.get(f"/c/{case.contact_token}")
    assert page.status_code == 200
    assert case.contact_token in page.text


def test_unknown_code_and_token_are_not_found(client):
    assert client.get("/cases/NOPE-999").status_code == 404
    assert client.get("/c/not-a-real-token").status_code == 404


def test_the_board_never_shows_a_phone_number(client):
    post_case(client)
    assert "9876543210" not in client.get("/").text


def test_the_sighting_form_says_the_owner_will_see_the_phone(client):
    """A finder types their number; the page must say who can see it."""
    case = _case_with_private_details()
    page = client.get(f"/cases/{case.code}")
    assert "The owner can see this number" in page.text
