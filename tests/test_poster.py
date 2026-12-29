from io import BytesIO

from PIL import Image

from app.poster import SIZES, _fit_name, render_poster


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


def test_unknown_size_is_refused():
    try:
        render_poster("Billu", "Juhu", "X", "https://example.test", None, "billboard")
    except KeyError:
        return
    raise AssertionError("expected KeyError for unknown size")
