"""The chat: who may read it, and the one thing it must never show."""

from sqlmodel import Session

from app import board, chat
from app.db import engine
from tests.test_cases import post_case


def _case(client) -> str:
    """Post a case and return its owner token."""
    private = post_case(client)
    return private.headers["location"].split("/c/")[-1]


def _thread_token(client, phone: str = "9000000001") -> str:
    _case(client)
    response = client.post(
        "/cases/BAN-001/sightings",
        data={
            "area": "Khar",
            "note": "Grey cat with a blue collar near the station",
            "reporter_name": "Asha",
            "reporter_phone": phone,
        },
        follow_redirects=False,
    )
    return response.headers["location"].split("/chat/")[-1]


# --- who can read a conversation ------------------------------------------------

def test_a_sighting_opens_a_chat_and_says_so(client):
    token = _thread_token(client)
    page = client.get(f"/chat/{token}")
    assert page.status_code == 200
    assert "Grey cat with a blue collar" in page.text


def test_a_stranger_cannot_open_a_chat(client):
    _thread_token(client)
    assert client.get("/chat/not-a-real-token").status_code == 404


def test_the_owner_can_read_the_chat_from_their_private_page(client):
    owner_token = _case(client)
    thread_token = _thread_token(client)

    page = client.get(f"/c/{owner_token}/chat/{thread_token}")
    assert page.status_code == 200
    assert "Grey cat with a blue collar" in page.text


def test_the_owner_page_lists_the_conversation(client):
    owner_token = _case(client)
    _thread_token(client)
    page = client.get(f"/c/{owner_token}")
    assert "Messages (1)" in page.text
    assert "Asha" in page.text


def test_a_thread_token_cannot_be_read_through_another_case(client):
    """Two different cases: the second owner must not read the first's chat."""
    thread_token = _thread_token(client)
    with Session(engine) as session:
        other = board.create_case(
            session,
            name="Kalu",
            species="cat",
            colour="black",
            pattern="solid",
            area="Kurla",
            description="black cat",
        )
        other_token = other.contact_token

    assert client.get(f"/c/{other_token}/chat/{thread_token}").status_code == 404


def test_an_owner_token_alone_does_not_open_a_thread(client):
    owner_token = _case(client)
    assert client.get(f"/c/{owner_token}/chat/not-a-thread").status_code == 404


# --- talking -------------------------------------------------------------------

def test_both_sides_can_talk_and_each_sees_the_other(client):
    owner_token = _case(client)
    thread_token = _thread_token(client)

    client.post(
        f"/c/{owner_token}/chat/{thread_token}",
        data={"body": "Thank you, is he still there?"},
        follow_redirects=False,
    )
    client.post(
        f"/chat/{thread_token}",
        data={"body": "Yes, near the tea stall"},
        follow_redirects=False,
    )

    finder_view = client.get(f"/chat/{thread_token}").text
    assert "is he still there" in finder_view
    assert "near the tea stall" in finder_view

    owner_view = client.get(f"/c/{owner_token}/chat/{thread_token}").text
    assert "near the tea stall" in owner_view


def test_an_empty_message_is_ignored(client):
    thread_token = _thread_token(client)
    client.post(f"/chat/{thread_token}", data={"body": "   "}, follow_redirects=False)
    with Session(engine) as session:
        thread = chat.thread_by_token(session, thread_token)
        assert len(chat.messages_for(session, thread)) == 1  # just the sighting


# --- the phone number rule -----------------------------------------------------

def test_neither_side_sees_the_others_phone_in_the_chat(client):
    owner_token = _case(client)
    thread_token = _thread_token(client, phone="9000000001")

    finder_view = client.get(f"/chat/{thread_token}").text
    owner_view = client.get(f"/c/{owner_token}/chat/{thread_token}").text

    assert "9000000001" not in finder_view
    assert "9000000001" not in owner_view
    # The owner still has it where it belongs: their private page.
    assert "9000000001" in client.get(f"/c/{owner_token}").text


# --- reporting ------------------------------------------------------------------

def test_reporting_a_conversation_is_stored(client):
    owner_token = _case(client)
    thread_token = _thread_token(client)

    response = client.post(
        f"/c/{owner_token}/chat/{thread_token}/report",
        data={"note": "asking for money"},
        follow_redirects=False,
    )
    assert response.status_code == 303

    with Session(engine) as session:
        thread = chat.thread_by_token(session, thread_token)
        assert thread.reported is True
        assert thread.report_note == "asking for money"
        assert thread in chat.reported_threads(session)

    assert "Reported" in client.get(f"/c/{owner_token}").text


def test_the_finder_can_report_too(client):
    thread_token = _thread_token(client)
    response = client.post(
        f"/chat/{thread_token}/report", data={"note": "rude"}, follow_redirects=False
    )
    assert response.status_code == 303
    assert "reported" in client.get(f"/chat/{thread_token}").text.lower()
