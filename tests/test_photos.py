"""Photo fingerprints: the same animal scores close, a different one scores far."""

import struct
import zlib
from io import BytesIO

import pytest
from PIL import Image, ImageDraw

from app import photos


def _png_claiming(width: int, height: int) -> bytes:
    """A 57-byte PNG that claims to be huge: a real header and no pixels.

    This is the shape of the problem the size check exists for. A small upload
    that decodes to gigabytes would take the process down while decoding it, so
    nothing here may be decoded.
    """

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", b"")
        + chunk(b"IEND", b"")
    )


def _cat_like(shade: int = 250) -> bytes:
    """A light photo with a dark blob in the middle: stands in for a white cat."""
    image = Image.new("RGB", (400, 300), (shade, shade, shade))
    draw = ImageDraw.Draw(image)
    draw.ellipse((120, 80, 280, 240), fill=(70, 70, 70))
    buffer = BytesIO()
    image.save(buffer, format="JPEG")
    return buffer.getvalue()


def _dog_like() -> bytes:
    """A dark, green-tinted photo: a different animal in a different place."""
    image = Image.new("RGB", (400, 300), (40, 70, 45))
    draw = ImageDraw.Draw(image)
    draw.rectangle((60, 60, 340, 260), fill=(20, 90, 30))
    buffer = BytesIO()
    image.save(buffer, format="JPEG")
    return buffer.getvalue()


def test_the_same_photo_scores_close_to_itself():
    photo = _cat_like()
    assert photos.distance(photos.signature(photo), photos.signature(photo)) < 0.05


def test_a_brighter_copy_of_the_same_photo_still_scores_close():
    assert photos.distance(
        photos.signature(_cat_like()), photos.signature(_cat_like(shade=235))
    ) < 0.15


def test_a_different_photo_scores_further_away():
    same = photos.distance(
        photos.signature(_cat_like()), photos.signature(_cat_like(shade=235))
    )
    different = photos.distance(photos.signature(_cat_like()), photos.signature(_dog_like()))
    assert different > same + 0.2


def test_distance_is_bounded_and_missing_signatures_are_far():
    assert photos.distance("", "") == 1.0
    assert 0.0 <= photos.distance(photos.signature(_cat_like()), photos.signature(_dog_like())) <= 1.0


def test_shrink_makes_a_big_photo_small_and_keeps_it_readable():
    big = BytesIO()
    Image.new("RGB", (3000, 2000), (200, 180, 160)).save(big, format="JPEG")
    small = photos.shrink(big.getvalue())
    assert len(small) < len(big.getvalue())
    assert max(Image.open(BytesIO(small)).size) == 900


def test_a_sideways_phone_photo_is_turned_the_right_way_up():
    """EXIF orientation 6 means 'rotate 90'. The stored photo should be upright."""
    image = Image.new("RGB", (400, 200), (255, 255, 255))
    exif = image.getexif()
    exif[274] = 6  # Orientation
    buffer = BytesIO()
    image.save(buffer, format="JPEG", exif=exif)
    turned = Image.open(BytesIO(photos.shrink(buffer.getvalue())))
    assert turned.size == (200, 400)


def test_an_image_with_too_many_pixels_is_refused_before_it_is_decoded():
    """9000 x 9000 is 81 megapixels: under Pillow's own bomb limit, over ours."""
    with pytest.raises(photos.PhotoTooLarge):
        photos.shrink(_png_claiming(9000, 9000))


def test_an_image_past_pillows_bomb_limit_is_refused_cleanly_too():
    with pytest.raises(photos.PhotoTooLarge):
        photos.shrink(_png_claiming(30000, 30000))


def test_the_message_tells_the_person_what_to_do():
    with pytest.raises(photos.PhotoTooLarge) as refused:
        photos.shrink(_png_claiming(9000, 9000))
    assert "smaller version" in str(refused.value)
