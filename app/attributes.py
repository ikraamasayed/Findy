"""The fixed attribute vocabulary: named fields, not free text.

Why a fixed list instead of letting a model write a sentence: a sentence cannot
be filtered, counted or compared, and a model that invents "a slight limp and a
worried expression" gives the owner nothing to confirm. Named fields with a
short list of values can be searched ("blue eyes", "chipped ear") and can be
corrected with one tap.

Every field says how far to trust a machine's reading of it:
- "reliable": a photo usually shows it (coat colour, eye colour, nose colour).
- "uncertain": a photo often does not (chipped ears, body condition, tail), so
  the app shows it as a suggestion with a low confidence, never as a fact.

The same table shape carries a person and an object profile. Only the animal
profile is used by the pages today; the other two are defined so the schema does
not have to change when the persons side is built (see DECISIONS.md for why it
is not built yet).
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    values: tuple[str, ...]
    reliable: bool = True
    multi: bool = False
    hint: str = ""


ANIMAL_FIELDS: tuple[Field, ...] = (
    Field("coat_primary", "Main coat colour",
          ("white", "black", "grey", "orange", "brown", "cream", "mixed"),
          hint="The colour of most of the body."),
    Field("coat_secondary", "Second colour",
          ("none", "white", "black", "grey", "orange", "brown", "cream"),
          hint="The other colour, if the coat is not one colour."),
    Field("markings", "Markings",
          ("patches", "stripes", "spots", "socks", "mask", "tuxedo", "none"),
          multi=True,
          hint="Where the second colour sits: patches, stripes, white socks, a dark mask."),
    Field("eyes", "Eye colour",
          ("blue", "green", "amber", "brown", "yellow", "odd"),
          hint="'Odd' means one eye differs from the other."),
    Field("nose", "Nose colour",
          ("pink", "black", "pink_with_spot", "brown")),
    Field("ears", "Ears",
          ("upright", "folded", "chipped", "notched", "tipped"),
          reliable=False, multi=True,
          hint="Chipped and notched are often too small to see in a photo."),
    Field("body", "Body condition",
          ("skinny", "normal", "fat"),
          reliable=False,
          hint="Hard to judge from a photo, and a missing animal loses weight fast."),
    Field("tail", "Tail",
          ("long", "short", "docked", "curled", "bushy"),
          reliable=False),
    Field("collar", "Collar",
          ("none", "blue", "red", "black", "green", "orange", "other")),
)

PERSON_FIELDS: tuple[Field, ...] = (
    Field("age_band", "Age", ("child", "teen", "adult", "older_adult")),
    Field("build", "Build", ("thin", "medium", "heavy"), reliable=False),
    Field("hair", "Hair", ("black", "brown", "grey", "white", "bald", "covered")),
    Field("top", "Top colour", ("white", "black", "blue", "red", "green", "grey", "other")),
    Field("bottom", "Bottom colour", ("white", "black", "blue", "grey", "other")),
    Field("glasses", "Glasses", ("yes", "no"), reliable=False),
    Field("bag", "Carrying", ("none", "backpack", "handbag", "shopping_bag"), reliable=False),
)

OBJECT_FIELDS: tuple[Field, ...] = (
    Field("kind", "What it is", ("phone", "bag", "wallet", "bicycle", "document", "other")),
    Field("colour", "Colour", ("black", "white", "silver", "blue", "red", "brown", "other")),
    Field("brand", "Brand or marking", ()),  # free text, kept short
)

PROFILES: dict[str, tuple[Field, ...]] = {
    "animal": ANIMAL_FIELDS,
    "person": PERSON_FIELDS,
    "object": OBJECT_FIELDS,
}


def fields_for(profile: str) -> tuple[Field, ...]:
    return PROFILES.get(profile, ANIMAL_FIELDS)


def field_by_name(profile: str, name: str) -> Field | None:
    for item in fields_for(profile):
        if item.name == name:
            return item
    return None


def clean_value(profile: str, name: str, value: str) -> str | None:
    """Return the value if it is one this field allows, else None.

    This is the only gate between a model's guess and the database, so it is
    deliberately strict: anything outside the vocabulary is dropped rather than
    stored.
    """
    item = field_by_name(profile, name)
    if item is None:
        return None
    value = (value or "").strip().lower().replace(" ", "_")
    if not value:
        return None
    if not item.values:  # free-text field such as a brand
        return value[:40]
    return value if value in item.values else None


@dataclass
class Proposal:
    """One attribute a machine read off a photo, before a person confirms it."""

    name: str
    value: str
    confidence: float
    source: str = "local"
    extras: dict = field(default_factory=dict)
