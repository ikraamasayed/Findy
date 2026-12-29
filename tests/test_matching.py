"""The found-photo flow: upload a photo, get the closest open cases first."""

from io import BytesIO

from PIL import Image, ImageDraw
from sqlmodel import Session

from app import board
from app.db import engine


def photo_of_a_white_cat(shade: int = 250) -> bytes:
    image = Image.new("RGB", (400, 300), (shade, shade, shade))
    draw = ImageDraw.Draw(image)
    draw.ellipse((120, 80, 280, 240), fill=(70, 70, 70))
    buffer = BytesIO()
    image.save(buffer, format="JPEG")
    return buffer.getvalue()


def photo_of_a_green_thing() -> bytes:
    image = Image.new("RGB", (400, 300), (40, 70, 45))
    buffer = BytesIO()
    image.save(buffer, format="JPEG")
    return buffer.getvalue()


def _seed() -> None:
    with Session(engine) as session:
        board.create_case(
            session,
            name="Billu",
            species="cat",
            colour="white",
            pattern="solid",
            area="Bandra West",
            description="white with a blue collar",
            photo_bytes=photo_of_a_white_cat(),
        )
        board.create_case(
            session,
            name="Kalu",
            species="cat",
            colour="black",
            pattern="solid",
            area="Kurla",
            description="black, thin, nervous",
            photo_bytes=photo_of_a_green_thing(),
        )


def test_the_matching_case_is_ranked_first(client):
    _seed()
    response = client.post(
        "/found",
        data={"species": "cat"},
        files={"photo": ("found.jpg", photo_of_a_white_cat(shade=235), "image/jpeg")},
    )
    assert response.status_code == 200
    body = response.text
    assert "Billu" in body and "Kalu" in body
    # Billu must come before Kalu in the rendered list.
    assert body.index("Billu") < body.index("Kalu")


def test_a_found_photo_without_an_upload_is_refused(client):
    response = client.post("/found", data={"species": "cat"})
    assert response.status_code == 400
    assert "add a photo" in response.text


def test_an_empty_board_says_so_instead_of_crashing(client):
    response = client.post(
        "/found",
        data={},
        files={"photo": ("found.jpg", photo_of_a_white_cat(), "image/jpeg")},
    )
    assert response.status_code == 200
    assert "No cases are close" in response.text


def test_a_reunited_case_is_left_out_of_the_shortlist(client):
    _seed()
    with Session(engine) as session:
        case = board.get_by_code(session, "BAN-001")
        board.mark_reunited(session, case, True)

    response = client.post(
        "/found",
        data={},
        files={"photo": ("found.jpg", photo_of_a_white_cat(), "image/jpeg")},
    )
    assert "Billu" not in response.text
    assert "Kalu" in response.text


def test_the_shortlist_is_capped_at_ten(client):
    with Session(engine) as session:
        for index in range(14):
            board.create_case(
                session,
                name=f"Pet {index}",
                species="cat",
                colour="white",
                pattern="solid",
                area="Juhu",
                description="white",
                photo_bytes=photo_of_a_white_cat(shade=240 + index),
            )
    with Session(engine) as session:
        matches = board.similar_cases(session, photo_of_a_white_cat())
    assert len(matches) == 10
