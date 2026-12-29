"""Attributes: the schema, the extractors, and the rule that only the owner confirms."""

import json
from io import BytesIO

import pytest
from PIL import Image
from sqlmodel import Session

from app import attributes, board, extract
from app.db import engine
from tests.test_cases import post_case


def white_cat_photo(shade: int = 248) -> bytes:
    """A pale photo with a dark shape in it: stands in for a white cat."""
    image = Image.new("RGB", (400, 300), (shade, shade, shade))
    for x in range(150, 250):
        for y in range(100, 200):
            image.putpixel((x, y), (30, 30, 30))
    buffer = BytesIO()
    image.save(buffer, format="JPEG")
    return buffer.getvalue()


def orange_cat_photo() -> bytes:
    image = Image.new("RGB", (400, 300), (215, 135, 60))
    buffer = BytesIO()
    image.save(buffer, format="JPEG")
    return buffer.getvalue()


# --- the schema -----------------------------------------------------------------

def test_only_values_in_the_vocabulary_survive():
    assert attributes.clean_value("animal", "eyes", "blue") == "blue"
    assert attributes.clean_value("animal", "eyes", "BLUE") == "blue"
    assert attributes.clean_value("animal", "eyes", "sad and hopeful") is None
    assert attributes.clean_value("animal", "no_such_field", "blue") is None


def test_every_field_says_whether_a_photo_can_be_trusted_for_it():
    reliable = {field.name for field in attributes.fields_for("animal") if field.reliable}
    assert "eyes" in reliable and "coat_primary" in reliable
    assert "ears" not in reliable and "body" not in reliable


def test_the_person_and_object_profiles_exist_for_later():
    assert attributes.fields_for("person") and attributes.fields_for("object")


# --- the local extractor --------------------------------------------------------

def test_local_extractor_reads_a_white_coat():
    proposals = extract.extract_local(white_cat_photo())
    by_name = {p.name: p for p in proposals}
    assert by_name["coat_primary"].value == "white"
    assert 0 < by_name["coat_primary"].confidence < 0.7  # it is a colour count, not an eye


def test_local_extractor_reads_an_orange_coat():
    proposals = extract.extract_local(orange_cat_photo())
    assert {p.name: p for p in proposals}["coat_primary"].value == "orange"


def test_local_extractor_never_guesses_eyes_or_ears():
    names = {p.name for p in extract.extract_local(white_cat_photo())}
    assert "eyes" not in names and "ears" not in names and "body" not in names


def test_extract_without_a_key_does_not_call_the_network(monkeypatch):
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)

    def never(*_):
        raise AssertionError("must not call the network without a key")

    proposals, used_model = extract.extract(white_cat_photo(), model_transport=never)
    assert proposals and used_model is False


# --- the model extractor --------------------------------------------------------

def test_model_reply_is_parsed_and_invalid_values_are_dropped():
    reply = json.dumps(
        {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "coat_primary": "white",
                                "eyes": "blue",
                                "ears": "chipped",
                                "body": "slightly overweight and anxious",
                                "confidence": {"coat_primary": 0.9, "eyes": 0.8, "ears": 0.4},
                            }
                        )
                    }
                }
            ]
        }
    ).encode()

    proposals = extract.extract_with_model(
        white_cat_photo(), transport=lambda *_: reply, api_key="k", model="m"
    )
    by_name = {p.name: p for p in proposals}
    assert by_name["eyes"].value == "blue"
    assert by_name["ears"].value == "chipped"
    assert by_name["ears"].confidence == 0.4
    assert "body" not in by_name  # "slightly overweight and anxious" is not a value we store


def test_a_broken_model_reply_raises_rather_than_guessing():
    with pytest.raises(extract.ExtractError):
        extract.extract_with_model(
            white_cat_photo(), transport=lambda *_: b'{"error": "rate limited"}', api_key="k"
        )


# --- the confirm flow, end to end ----------------------------------------------

def _case_with_proposals():
    with Session(engine) as session:
        case = board.create_case(
            session,
            name="Billu",
            species="cat",
            colour="white",
            pattern="solid",
            area="Bandra West",
            description="white, blue collar",
            photo_bytes=white_cat_photo(),
        )
        board.save_proposals(session, case, extract.extract_local(white_cat_photo()))
        return case.code, case.contact_token


def test_proposals_are_stored_unconfirmed_and_stay_out_of_search(client):
    code, _token = _case_with_proposals()
    with Session(engine) as session:
        case = board.get_by_code(session, code)
        rows = board.attributes_for(session, case)
        assert rows and all(row.confirmed is False for row in rows)
        assert board.attributes_for(session, case, confirmed=True) == []

    # The public page shows nothing, and the attribute filter finds nothing.
    assert "Main coat colour" not in client.get(f"/cases/{code}").text
    assert code not in client.get("/?attribute=coat_primary:white").text


def test_owner_confirmation_makes_an_attribute_public_and_searchable(client):
    code, token = _case_with_proposals()
    response = client.post(
        f"/c/{token}/attributes",
        data={"coat_primary": "white", "eyes": "blue", "ears": ""},
        follow_redirects=False,
    )
    assert response.status_code == 303

    page = client.get(f"/cases/{code}").text
    assert "Main coat colour" in page and "white" in page
    assert "Eye colour" in page and "blue" in page

    # Search finds it by word, and by the structured filter.
    assert code in client.get("/?q=blue+eyes").text
    assert code in client.get("/?attribute=eyes:blue").text
    assert code not in client.get("/?attribute=eyes:green").text


def test_a_blank_answer_clears_the_attribute(client):
    code, token = _case_with_proposals()
    client.post(
        f"/c/{token}/attributes",
        data={"coat_primary": "", "eyes": ""},
        follow_redirects=False,
    )
    with Session(engine) as session:
        case = board.get_by_code(session, code)
        assert board.attributes_for(session, case, confirmed=True) == []


def test_the_owner_page_shows_what_was_read_before_confirming(client):
    _code, token = _case_with_proposals()
    page = client.get(f"/c/{token}").text
    assert "What we read off the photo" in page
    assert "We read:" in page


def test_posting_a_case_through_the_form_proposes_attributes(client):
    post_case(client)
    with Session(engine) as session:
        case = board.get_by_code(session, "BAN-001")
        rows = board.attributes_for(session, case)
        assert rows, "posting with a photo should leave proposals to confirm"


def test_a_confirmed_coat_colour_corrects_the_case_colour(client):
    """The card must not say "white cat" while the attributes say grey."""
    code, token = _case_with_proposals()
    client.post(
        f"/c/{token}/attributes",
        data={"coat_primary": "grey"},
        follow_redirects=False,
    )
    with Session(engine) as session:
        case = board.get_by_code(session, code)
        assert case.colour == "grey"


def test_confirmed_markings_correct_the_card_pattern(client):
    """"solid" must not sit above an attribute that says "stripes"."""
    code, token = _case_with_proposals()
    client.post(
        f"/c/{token}/attributes",
        data={"markings": "stripes"},
        follow_redirects=False,
    )
    with Session(engine) as session:
        case = board.get_by_code(session, code)
        assert case.pattern == "tabby"


def test_a_marking_with_no_short_word_becomes_unknown_not_wrong(client):
    code, token = _case_with_proposals()
    client.post(
        f"/c/{token}/attributes",
        data={"markings": "patches"},
        follow_redirects=False,
    )
    with Session(engine) as session:
        case = board.get_by_code(session, code)
        assert case.pattern == "unknown"
