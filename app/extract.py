"""Read attributes off a photo, and never trust the reading.

Two extractors, both returning proposals that a person then confirms:

- `extract_local`: Pillow only. Counts how much of the animal's photo is each
  named colour and what the second colour is doing. It runs on the free host, in
  milliseconds, with no key and no bill. It is good at coat colour and honest
  about the rest: it never guesses eye colour, ears or body condition.
- `extract_with_model`: a vision model over NVIDIA NIM, used only when
  NVIDIA_API_KEY is set. That is the one that can see eyes, nose, chipped ears
  and body condition. Its reply is parsed field by field through
  `attributes.clean_value`, so a hallucinated value is dropped instead of stored.

Nothing here writes to the database. `board.save_proposals` stores proposals as
unconfirmed, and only the owner's confirmations become searchable.
"""

import base64
import json
import os
import urllib.request
from io import BytesIO

from app.attributes import ANIMAL_FIELDS, Proposal, clean_value

# Named colours, as the middle of each range we will recognise. The order
# matters only for how ties break.
PALETTE = {
    "white": (245, 245, 240),
    "cream": (225, 205, 170),
    "grey": (128, 128, 128),
    "black": (25, 25, 25),
    "brown": (110, 75, 45),
    "orange": (215, 135, 60),
}

# A colour has to cover at least this much of the photo to be called the main
# coat, and this much to count as a second colour.
PRIMARY_SHARE = 0.45
SECONDARY_SHARE = 0.12


def _named_colour(rgb: tuple[int, int, int]) -> str:
    """The nearest named colour to an RGB triple, by plain distance."""
    best, best_distance = "grey", None
    for name, target in PALETTE.items():
        distance = sum((a - b) ** 2 for a, b in zip(rgb, target))
        if best_distance is None or distance < best_distance:
            best, best_distance = name, distance
    return best


def _colour_shares(photo_bytes: bytes) -> dict[str, float]:
    """What fraction of the photo is each named colour."""
    from PIL import Image

    image = Image.open(BytesIO(photo_bytes)).convert("RGB")
    image.thumbnail((96, 96), Image.LANCZOS)
    counts = {name: 0 for name in PALETTE}
    total = 0
    for r, g, b in image.getdata():
        counts[_named_colour((r, g, b))] += 1
        total += 1
    total = total or 1
    return {name: count / total for name, count in counts.items()}


def extract_local(photo_bytes: bytes) -> list[Proposal]:
    """Coat colour and markings, from the pixels alone.

    Confidence is deliberately low: this is a colour count, not an eye.
    """
    shares = _colour_shares(photo_bytes)
    ranked = sorted(shares.items(), key=lambda pair: pair[1], reverse=True)
    primary, primary_share = ranked[0]
    second, second_share = ranked[1]

    proposals = [
        Proposal("coat_primary", primary, round(min(0.65, 0.35 + primary_share / 2), 2))
    ]
    if primary_share < PRIMARY_SHARE:
        proposals[0].confidence = 0.35  # a busy photo: a person should decide

    if second_share >= SECONDARY_SHARE:
        proposals.append(
            Proposal("coat_secondary", second, round(min(0.55, 0.25 + second_share), 2))
        )
        proposals.append(Proposal("markings", "patches", 0.4))
    else:
        proposals.append(Proposal("coat_secondary", "none", 0.45))

    return proposals


NIM_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
# A vision-capable NIM model. Free tier, no card; the name is checked against
# the live catalogue by the request itself, which returns a clear error if the
# model is not there.
DEFAULT_VISION_MODEL = os.environ.get("NIM_VISION_MODEL", "meta/llama-3.2-11b-vision-instruct")

ATTRIBUTE_PROMPT = (
    "You describe a missing pet from one photo for a lost-and-found board. "
    "Reply with JSON only, one key per field, and use only these values:\n"
    + "\n".join(
        f"- {field.name}: one of {', '.join(field.values) or 'free text'}"
        for field in ANIMAL_FIELDS
    )
    + "\nAlso add \"confidence\": an object from 0 to 1 for each field you filled. "
    "If the photo does not show a field clearly, leave that key out rather than "
    "guessing. Never describe anything that is not visible."
)


class ExtractError(RuntimeError):
    pass


def _post(url: str, body: bytes, headers: dict) -> bytes:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=45) as response:  # noqa: S310 - fixed https URL
        return response.read()


def extract_with_model(
    photo_bytes: bytes,
    *,
    transport=_post,
    api_key: str | None = None,
    model: str | None = None,
) -> list[Proposal]:
    """Ask a vision model for the attributes, then keep only valid values."""
    key = api_key if api_key is not None else os.environ.get("NVIDIA_API_KEY", "")
    if not key:
        raise ExtractError("NVIDIA_API_KEY is not set")

    image_b64 = base64.b64encode(photo_bytes).decode("ascii")
    payload = {
        "model": model or DEFAULT_VISION_MODEL,
        "messages": [
            {"role": "system", "content": ATTRIBUTE_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Describe this animal."},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"},
                    },
                ],
            },
        ],
        "temperature": 0,
        "max_tokens": 400,
    }
    raw = transport(
        NIM_URL,
        json.dumps(payload).encode("utf-8"),
        {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        content = json.loads(raw)["choices"][0]["message"]["content"]
        answer = json.loads(content)
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as error:
        raise ExtractError(f"unexpected reply: {raw[:200]!r}") from error

    confidences = answer.pop("confidence", {}) if isinstance(answer, dict) else {}
    proposals: list[Proposal] = []
    for name, value in answer.items():
        if isinstance(value, list):
            value = value[0] if value else ""
        cleaned = clean_value("animal", name, str(value))
        if not cleaned:
            continue
        confidence = confidences.get(name, 0.5) if isinstance(confidences, dict) else 0.5
        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            confidence = 0.5
        proposals.append(
            Proposal(name, cleaned, round(min(0.95, max(0.05, confidence)), 2), source="model")
        )
    return proposals


def extract(photo_bytes: bytes, *, model_transport=None, api_key: str | None = None):
    """The local read always runs; the model read runs when a key is configured.

    Returns (proposals, used_model). A model failure never loses the local read.
    """
    proposals = extract_local(photo_bytes)
    used_model = False
    if api_key or os.environ.get("NVIDIA_API_KEY"):
        try:
            proposals = extract_with_model(
                photo_bytes, transport=model_transport or _post, api_key=api_key
            ) or proposals
            used_model = True
        except (ExtractError, OSError, ValueError):
            used_model = False
    return proposals, used_model
