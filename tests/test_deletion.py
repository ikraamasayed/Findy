"""Deleting a case, expiry, and the private page for reports."""

from datetime import timedelta

from sqlalchemy import text
from sqlmodel import Session

from app import board, chat, clock
from app.attribute_models import CaseAttribute
from app.chat_models import ChatMessage, ChatThread
from app.config import ADMIN_KEY, EXPIRY_DAYS
from app.db import engine
from app.models import Case, Sighting
from tests.test_cases import post_case


def _owner_token(client) -> str:
    return post_case(client).headers["location"].split("/c/")[-1]


def _counts(case_id: int) -> dict[str, int]:
    with Session(engine) as session:
        return {
            "case": len(session.exec(Case.__table__.select().where(Case.__table__.c.id == case_id)).all()),
            "attributes": len(session.exec(CaseAttribute.__table__.select().where(CaseAttribute.__table__.c.case_id == case_id)).all()),
            "sightings": len(session.exec(Sighting.__table__.select().where(Sighting.__table__.c.case_id == case_id)).all()),
            "threads": len(session.exec(ChatThread.__table__.select().where(ChatThread.__table__.c.case_id == case_id)).all()),
        }


def _case_id(code: str) -> int:
    with Session(engine) as session:
        return board.get_by_code(session, code).id


# --- deleting -------------------------------------------------------------------

def test_the_owner_can_delete_their_case_and_it_really_goes(client):
    owner_token = _owner_token(client)
    client.post(
        "/cases/BAN-001/sightings",
        data={"area": "Khar", "note": "saw him", "reporter_phone": "9000000001"},
        follow_redirects=False,
    )
    with Session(engine) as session:
        case = board.get_by_code(session, "BAN-001")
        board.save_proposals(session, case, [])
        case_id = case.id
    assert _counts(case_id)["attributes"] > 0  # the extractor ran on the photo

    response = client.post(
        f"/c/{owner_token}/delete",
        data={"confirm": "BAN-001"},
        follow_redirects=False,
    )
    assert response.status_code == 200
    assert "The case is deleted" in response.text

    # The public page is gone, and so is every row that belonged to the case.
    assert client.get("/cases/BAN-001").status_code == 404
    assert client.get(f"/c/{owner_token}").status_code == 404
    assert "BAN-001" not in client.get("/").text
    assert _counts(case_id) == {"case": 0, "attributes": 0, "sightings": 0, "threads": 0}


def test_the_photo_bytes_are_gone_not_hidden(client):
    owner_token = _owner_token(client)
    client.post(f"/c/{owner_token}/delete", data={"confirm": "BAN-001"}, follow_redirects=False)
    with engine.connect() as connection:
        remaining = connection.execute(
            text("select count(*) from \"case\" where photo is not null")
        ).scalar()
    assert remaining == 0


def test_the_chat_goes_with_the_case(client):
    owner_token = _owner_token(client)
    thread_token = client.post(
        "/cases/BAN-001/sightings",
        data={"area": "Khar", "note": "saw him", "reporter_phone": "9000000001"},
        follow_redirects=False,
    ).headers["location"].split("/chat/")[-1]

    client.post(f"/c/{owner_token}/delete", data={"confirm": "BAN-001"}, follow_redirects=False)

    assert client.get(f"/chat/{thread_token}").status_code == 404
    with Session(engine) as session:
        assert session.exec(ChatMessage.__table__.select()).all() == []


def test_a_wrong_confirmation_deletes_nothing(client):
    owner_token = _owner_token(client)
    response = client.post(
        f"/c/{owner_token}/delete", data={"confirm": "NOPE"}, follow_redirects=False
    )
    assert response.status_code == 400
    assert client.get("/cases/BAN-001").status_code == 200


def test_a_made_up_token_cannot_delete_anything(client):
    _owner_token(client)
    assert client.post("/c/not-a-token/delete", data={"confirm": "BAN-001"}).status_code == 404
    assert client.get("/cases/BAN-001").status_code == 200


# --- expiry ---------------------------------------------------------------------

def _age_case_named(code: str, days: int) -> str:
    with Session(engine) as session:
        case = board.get_by_code(session, code)
        case.created_at = clock.now() - timedelta(days=days)
        session.add(case)
        session.commit()
        return case.code


def _age_case(days: int) -> str:
    with Session(engine) as session:
        case = board.get_by_code(session, "BAN-001")
        case.created_at = clock.now() - timedelta(days=days)
        session.add(case)
        session.commit()
        return case.code


def test_an_old_case_is_deleted_on_its_own(client):
    _owner_token(client)
    _age_case(EXPIRY_DAYS + 1)
    board._last_purge = None  # the sweep is rate-limited per process
    client.get("/")  # opening the board runs the purge
    assert client.get("/cases/BAN-001").status_code == 404


def test_the_sweep_is_rate_limited_so_it_cannot_slow_every_page(client):
    """Housekeeping runs at most every half hour, not on every request."""
    _owner_token(client)
    _age_case(EXPIRY_DAYS + 1)
    board._last_purge = None
    client.get("/")  # this request sweeps
    assert client.get("/cases/BAN-001").status_code == 404

    # A second case ages past the window, but the sweep is not due again yet,
    # so it is still there. That is the trade: an old row can live half an hour
    # longer rather than every page view paying for a scan.
    with Session(engine) as session:
        second = board.create_case(
            session,
            name="Kalu",
            species="cat",
            colour="black",
            pattern="solid",
            area="Kurla",
            description="black cat",
        )
    _age_case_named(second.code, EXPIRY_DAYS + 1)
    client.get("/")
    assert client.get(f"/cases/{second.code}").status_code == 200


def test_an_expired_case_goes_even_if_nobody_opens_the_board(client):
    """A poster QR lands on the case page, not the board.

    The sweep moved off startup, so the case page has to run it too: otherwise
    a case past its 120 days stays reachable for as long as nobody opens the
    board, and expiry is a privacy promise rather than a hint.
    """
    post_case(client)
    _age_case(EXPIRY_DAYS + 1)
    board._last_purge = None

    assert client.get("/cases/BAN-001").status_code == 404


def test_a_case_inside_the_window_is_left_alone(client):
    _owner_token(client)
    _age_case(EXPIRY_DAYS - 30)
    board._last_purge = None
    client.get("/")
    assert client.get("/cases/BAN-001").status_code == 200


def test_the_owner_is_warned_before_a_case_expires(client):
    owner_token = _owner_token(client)
    _age_case(EXPIRY_DAYS - 3)
    page = client.get(f"/c/{owner_token}").text
    assert "will be deleted soon" in page
    assert "3 days" in page


# --- the reported page ----------------------------------------------------------

def _reported_thread(client) -> str:
    owner_token = _owner_token(client)
    thread_token = client.post(
        "/cases/BAN-001/sightings",
        data={"area": "Khar", "note": "send money", "reporter_phone": "9000000001"},
        follow_redirects=False,
    ).headers["location"].split("/chat/")[-1]
    client.post(
        f"/c/{owner_token}/chat/{thread_token}/report",
        data={"note": "asking for money"},
        follow_redirects=False,
    )
    return thread_token


def test_the_reported_page_is_closed_without_the_key(client):
    _reported_thread(client)
    assert client.get("/admin").status_code == 404
    assert client.get("/admin?key=wrong").status_code == 404


def test_the_reported_page_shows_what_was_reported(client):
    _reported_thread(client)
    page = client.get(f"/admin?key={ADMIN_KEY}")
    assert page.status_code == 200
    assert "asking for money" in page.text
    assert "send money" in page.text


def test_admin_can_delete_a_case_from_the_reported_page(client):
    _reported_thread(client)
    response = client.post(
        "/admin/delete/BAN-001", data={"key": ADMIN_KEY}, follow_redirects=False
    )
    assert response.status_code == 303
    assert client.get("/cases/BAN-001").status_code == 404
