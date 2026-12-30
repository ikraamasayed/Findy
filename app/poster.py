"""Make the printable / shareable poster for a case.

Two sizes:
- "whatsapp": 1080 x 1920, a phone status (9:16)
- "print":    2480 x 3508, A4 at 300 dpi, for a building noticeboard

Public data only: the name, the area, the case code and the case link.
Never the exact location or the contact token.
"""

from io import BytesIO

# Pillow and qrcode are imported inside the functions that use them. A poster
# is one route out of a dozen, and a cold start should not load an image
# library to answer /health.

SIZES = {"whatsapp": (1080, 1920), "print": (2480, 3508)}
PAPER = (250, 249, 245)      # warm off-white background
INK = (20, 20, 19)           # near-black text
CORAL = (201, 100, 66)       # "still missing" colour (see design notes)
PHOTO_PLACEHOLDER = (244, 228, 220)


def _font(px: int):
    """A readable font at a given pixel size. Falls back to Pillow's default."""
    from PIL import ImageFont
    for name in ("arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, px)
        except OSError:
            continue
    return ImageFont.load_default(size=px)


def _fit_name(
    name: str,
    max_width: int,
    max_font_size: int,
    min_font_size: int,
):
    """Shrink the name until it fits, then truncate with an ellipsis if needed."""
    for px in range(max_font_size, min_font_size, -1):
        font = _font(px)
        if font.getlength(name) <= max_width:
            return name, font

    font = _font(min_font_size)
    if font.getlength(name) <= max_width:
        return name, font

    shortened = name
    while shortened and font.getlength(f"{shortened}…") > max_width:
        shortened = shortened[:-1]
    return f"{shortened}…", font


def _qr_image(url: str, box: int):
    import qrcode
    from PIL import Image

    qr = qrcode.make(url).get_image().convert("RGB")
    return qr.resize((box, box))


def render_poster(
    name: str,
    area: str,
    case_code: str,
    case_url: str,
    photo_bytes: bytes | None = None,
    size: str = "whatsapp",
) -> bytes:
    """Return the poster as PNG bytes. Raises KeyError for an unknown size."""
    from PIL import Image, ImageDraw, ImageOps

    width, height = SIZES[size]
    scale = width / 1080  # all sizes are drawn from the 1080-wide design

    canvas = Image.new("RGB", (width, height), PAPER)
    draw = ImageDraw.Draw(canvas)

    # Photo: top 60% of the poster, cropped to fill.
    photo_h = int(height * 0.6)
    if photo_bytes:
        photo = ImageOps.exif_transpose(Image.open(BytesIO(photo_bytes))).convert("RGB")
        photo = ImageOps.fit(photo, (width, photo_h))
    else:
        photo = Image.new("RGB", (width, photo_h), PHOTO_PLACEHOLDER)
    canvas.paste(photo, (0, 0))

    margin = int(60 * scale)
    y = photo_h + margin

    # Status banner: still missing is coral.
    banner_font = _font(int(56 * scale))
    draw.text((margin, y), "MISSING", font=banner_font, fill=CORAL)
    y += int(90 * scale)

    name_text, name_font = _fit_name(
        name,
        max_width=width - 2 * margin,
        max_font_size=int(120 * scale),
        min_font_size=int(48 * scale),
    )
    draw.text((margin, y), name_text, font=name_font, fill=INK)
    y += int(150 * scale)

    # Area and case code: small.
    small = _font(int(48 * scale))
    draw.text((margin, y), f"Last seen in {area}", font=small, fill=INK)
    y += int(70 * scale)
    draw.text((margin, y), f"Case code: {case_code}", font=small, fill=INK)

    # QR to the case page, bottom right.
    qr_box = int(360 * scale)
    qr = _qr_image(case_url, qr_box)
    canvas.paste(qr, (width - qr_box - margin, height - qr_box - margin))
    # The label sits at the bottom-left, so it never overlaps the text block above.
    draw.text(
        (margin, height - margin - int(50 * scale)),
        "Scan to see the case",
        font=_font(int(44 * scale)),
        fill=INK,
    )

    out = BytesIO()
    # optimize=True costs about 0.9s of CPU here against 0.3s at the default
    # compress level, for 3% smaller bytes: on the free instance's shared CPU
    # that is most of the ten seconds a poster used to take.
    canvas.save(out, format="PNG", compress_level=6)
    return out.getvalue()
