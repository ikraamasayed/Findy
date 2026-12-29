from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

from app.poster import SIZES, _fit_name, _font, render_poster


def _sample_photo() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (400, 300), (200, 180, 160)).save(buf, format="JPEG")
    return buf.getvalue()


def test_whatsapp_poster_has_phone_size_and_is_png():
    data = render_poster("Billu", "Bandra West", "BIL-042", "https://example.test/c/1", _sample_photo(), "whatsapp")
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert Image.open(BytesIO(data)).size == SIZES["whatsapp"]


def test_print_poster_is_a4_at_300dpi():
    data = render_poster("Billu", "Bandra West", "BIL-042", "https://example.test/c/1", None, "print")
    assert Image.open(BytesIO(data)).size == (2480, 3508)


def test_long_name_is_shortened_not_crashed():
    data = render_poster("A" * 200, "Juhu", "JUH-001", "https://example.test/c/2", None, "whatsapp")
    assert len(data) > 0


def test_name_shrinks_to_measured_width_before_ellipsis():
    name = "W" * 20
    fitted, font = _fit_name(name, max_width=960, max_font_size=120, min_font_size=48)

    assert fitted == name
    assert font.size < 120
    assert font.getlength(fitted) <= 960


def test_name_uses_ellipsis_at_the_smallest_size_only_if_still_too_wide():
    fitted, font = _fit_name("W" * 200, max_width=960, max_font_size=120, min_font_size=48)

    assert font.size == 48
    assert fitted.endswith("…")
    assert font.getlength(fitted) <= 960


def test_devanagari_font_and_open_font_license_are_bundled():
    app_dir = Path(__file__).resolve().parents[1] / "app"
    font_path = app_dir / "fonts" / "NotoSansDevanagari.ttf"
    license_path = app_dir / "fonts" / "OFL.txt"

    assert font_path.is_file()
    assert license_path.is_file()
    assert "SIL OPEN FONT LICENSE Version 1.1" in license_path.read_text(encoding="utf-8")
    font = _font(48)
    assert Path(font.path).resolve() == font_path.resolve()
    assert font.getlength("बिल्ली") > 0


def test_exif_orientation_six_rotates_photo_before_poster_crop():
    photo = Image.new("RGB", (400, 200))
    draw = ImageDraw.Draw(photo)
    draw.rectangle((0, 0, 199, 199), fill=(255, 0, 0))
    draw.rectangle((200, 0, 399, 199), fill=(0, 0, 255))
    exif = photo.getexif()
    exif[274] = 6
    photo_bytes = BytesIO()
    photo.save(photo_bytes, format="JPEG", quality=100, subsampling=0, exif=exif)

    poster = Image.open(
        BytesIO(render_poster("Billu", "Bandra", "BIL-042", "https://example.test", photo_bytes.getvalue()))
    )
    photo_height = int(SIZES["whatsapp"][1] * 0.6)
    top = poster.getpixel((SIZES["whatsapp"][0] // 2, photo_height // 4))
    bottom = poster.getpixel((SIZES["whatsapp"][0] // 2, photo_height * 3 // 4))

    assert top[0] > top[2] * 2
    assert bottom[2] > bottom[0] * 2


def test_unknown_size_is_refused():
    try:
        render_poster("Billu", "Juhu", "X", "https://example.test", None, "billboard")
    except KeyError:
        return
    raise AssertionError("expected KeyError for unknown size")
