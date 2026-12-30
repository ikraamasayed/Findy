"""A case code is handed out once and never again.

A code is printed on a poster, sent over WhatsApp and encoded in a QR. If a
deleted code came back, someone scanning an old poster would land on a different
pet, and a browser that cached the old photo would show the wrong animal.
"""

from sqlmodel import Session

from app import board
from app.db import engine
from app.models import Case
from tests.test_cases import post_case


def _code_of(response) -> str:
    return response.headers["location"].split("/c/")[-1]


def test_a_deleted_code_is_not_handed_out_again(client):
    token = _code_of(post_case(client))
    assert client.get("/cases/BAN-001").status_code == 200

    deleted = client.post(f"/c/{token}/delete", data={"confirm": "BAN-001"})
    assert deleted.status_code == 200
    assert "deleted" in deleted.text.lower()
    assert client.get("/cases/BAN-001").status_code == 404

    again = post_case(client)
    assert again.headers["location"] != f"/c/{token}"
    assert client.get("/cases/BAN-001").status_code == 404
    assert client.get("/cases/BAN-002").status_code == 200


def test_the_counter_starts_above_the_cases_already_on_the_board():
    """The live board predates the counter: it must not hand out a used number."""
    with Session(engine) as session:
        # A case that was on the board before any counter existed.
        session.add(Case(code="BAN-007", name="Old", species="cat", colour="grey",
                         pattern="solid", area="Bandra West", description="",
                         contact_token="old-token"))
        session.commit()

        assert board.next_code(session, "Bandra West") == "BAN-008"
        assert board.next_code(session, "Bandra West") == "BAN-009"


def test_two_areas_keep_their_own_numbers():
    with Session(engine) as session:
        assert board.next_code(session, "Bandra West") == "BAN-001"
        assert board.next_code(session, "Juhu") == "JUH-001"
        assert board.next_code(session, "Bandra West") == "BAN-002"
