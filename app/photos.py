"""Photos: shrink them, fingerprint them, and compare the fingerprints.

Two jobs, both done on our own machine with Pillow, no API key and no bill:

1. `shrink()` makes an upload small enough to keep in the database.
2. `signature()` turns a photo into a short string that can be compared with
   another photo's string. It is two cheap fingerprints added together:
   - a difference hash (dHash): 64 bits describing the light/dark pattern,
     which survives resizing and small brightness changes;
   - a colour histogram: how much of the photo is each of 27 colour buckets.

Comparing fingerprints is NOT identifying an animal. It ranks photos so a
person can look at the top ten. See DECISIONS.md for the honest accuracy.
"""

from io import BytesIO

from app.config import PHOTO_MAX_SIDE

BUCKETS = 3  # 3 levels of red x green x blue = 27 buckets


def _open(photo_bytes: bytes):
    """Open a photo, apply the camera's EXIF rotation, and drop transparency.

    Pillow is imported here rather than at the top of the module: it takes a
    few hundred milliseconds to import, and the first request after a cold
    start should not pay for a library it may not need.
    """
    from PIL import Image, ImageOps

    image = Image.open(BytesIO(photo_bytes))
    image = ImageOps.exif_transpose(image)  # a phone photo taken sideways
    if image.mode in ("RGBA", "LA", "P"):
        background = Image.new("RGB", image.size, (255, 255, 255))
        image = image.convert("RGBA")
        background.paste(image, mask=image.split()[-1])
        return background
    return image.convert("RGB")


def shrink(photo_bytes: bytes) -> bytes:
    """Return a JPEG no bigger than PHOTO_MAX_SIDE on its long edge.

    A 4 MB phone photo becomes roughly 100 KB, which is what makes storing it
    in the database sensible. Raises PIL.UnidentifiedImageError if the bytes
    are not an image, so callers can reject the upload.
    """
    from PIL import Image

    image = _open(photo_bytes)
    image.thumbnail((PHOTO_MAX_SIDE, PHOTO_MAX_SIDE), Image.LANCZOS)
    out = BytesIO()
    image.save(out, format="JPEG", quality=82, optimize=True)
    return out.getvalue()


def _difference_hash(image) -> int:
    """64 bits: for each of 8x8 neighbours, is the left pixel brighter?"""
    from PIL import Image

    small = image.convert("L").resize((9, 8), Image.LANCZOS)
    pixels = list(small.getdata())
    bits = 0
    for row in range(8):
        for column in range(8):
            left = pixels[row * 9 + column]
            right = pixels[row * 9 + column + 1]
            bits = (bits << 1) | (1 if left > right else 0)
    return bits


def _colour_histogram(image) -> list[float]:
    """27 fractions that add up to 1: how much of the photo is each colour."""
    from PIL import Image

    small = image.resize((64, 64), Image.LANCZOS)
    counts = [0] * (BUCKETS ** 3)
    for r, g, b in small.getdata():
        # 0-255 divided into BUCKETS equal parts, with 255 landing in the last.
        index = (
            min(r * BUCKETS // 256, BUCKETS - 1) * BUCKETS * BUCKETS
            + min(g * BUCKETS // 256, BUCKETS - 1) * BUCKETS
            + min(b * BUCKETS // 256, BUCKETS - 1)
        )
        counts[index] += 1
    total = sum(counts) or 1
    return [count / total for count in counts]


def signature(photo_bytes: bytes) -> str:
    """The comparable fingerprint, stored in Case.photo_signature."""
    image = _open(photo_bytes)
    bits = _difference_hash(image)
    histogram = ",".join(f"{value:.4f}" for value in _colour_histogram(image))
    return f"{bits:016x};{histogram}"


def _split(sig: str) -> tuple[int, list[float]]:
    hash_part, _, histogram_part = sig.partition(";")
    values = [float(value) for value in histogram_part.split(",") if value] or [0.0]
    return int(hash_part, 16), values


def distance(sig_a: str, sig_b: str) -> float:
    """How different two photos are, from 0.0 (same) to 1.0 (unrelated).

    Two halves, because they fail in different places: the hash notices shape
    and contrast, the histogram notices colour. A photo of the same white cat
    on two different streets scores low; two different black cats on the same
    street score higher than you would like, which is why a person confirms.
    """
    if not sig_a or not sig_b:
        return 1.0
    hash_a, hist_a = _split(sig_a)
    hash_b, hist_b = _split(sig_b)
    hash_distance = bin(hash_a ^ hash_b).count("1") / 64
    width = min(len(hist_a), len(hist_b))
    histogram_distance = 0.5 * sum(
        abs(hist_a[i] - hist_b[i]) for i in range(width)
    )
    return round(0.55 * hash_distance + 0.45 * histogram_distance, 4)
