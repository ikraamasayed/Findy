"""The queries the app makes, kept out of the routes so they can be tested.

Every function here takes a Session and plain values, and returns model
objects. No HTTP, no templates: that is what makes them easy to test.
"""

import secrets
from datetime import datetime, timedelta

from sqlmodel import Session, select

from app import areas, clock, photos
from app.config import MATCH_DAYS
from app.models import Case, Sighting
from app.normalise import normalise_case, query_terms

SPECIES = ["cat", "dog", "rabbit", "parrot", "other"]
COLOURS = ["white", "black", "brown", "orange", "grey", "golden", "mixed"]
PATTERNS = ["solid", "tabby", "calico", "tuxedo", "points", "unknown"]
STATUSES = ["missing", "reunited"]


def _searchable(normalised: str) -> str:
    """Wrap the normalised text in spaces.

    Then " cat " can only match a whole word, and searching for "cat" cannot
    find "cattle". Cheap, portable, and it works the same on SQLite and
    PostgreSQL.
    """
    return f" {normalised} "


def next_code(session: Session, area: str) -> str:
    """The next readable code for an area: BAN-001, BAN-002, ..."""
    prefix = areas.code_for(area)
    count = len(session.exec(select(Case).where(Case.code.startswith(prefix))).all())
    while True:
        count += 1
        code = f"{prefix}-{count:03d}"
        if not session.exec(select(Case).where(Case.code == code)).first():
            return code


def create_case(
    session: Session,
    *,
    name: str,
    species: str,
    colour: str,
    pattern: str,
    area: str,
    description: str,
    reporter_name: str = "",
    reporter_phone: str = "",
    photo_bytes: bytes | None = None,
    last_seen_at: datetime | None = None,
    lat: float | None = None,
    lon: float | None = None,
) -> Case:
    """Store one case. The caller has already validated the values."""
    case = Case(
        code=next_code(session, area),
        name=name.strip(),
        species=species,
        colour=colour,
        pattern=pattern,
        area=area,
        description=description.strip(),
        description_normalised=_searchable(
            normalise_case(name, f"{description} {colour} {pattern}", species)
        ),
        contact_token=secrets.token_urlsafe(16),
        reporter_name=reporter_name.strip(),
        reporter_phone=reporter_phone.strip(),
        last_seen_at=last_seen_at or clock.now(),
        lat=lat,
        lon=lon,
    )
    if photo_bytes:
        case.photo = photos.shrink(photo_bytes)
        case.photo_signature = photos.signature(case.photo)
    session.add(case)
    session.commit()
    session.refresh(case)
    return case


def get_by_code(session: Session, code: str) -> Case | None:
    return session.exec(select(Case).where(Case.code == code)).first()


def get_by_token(session: Session, token: str) -> Case | None:
    return session.exec(select(Case).where(Case.contact_token == token)).first()


def search_cases(
    session: Session,
    *,
    q: str = "",
    species: str = "",
    area: str = "",
    status: str = "missing",
    limit: int = 60,
) -> list[Case]:
    """The board's search: words, species, area, and missing-or-reunited."""
    statement = select(Case)
    if status in STATUSES:
        statement = statement.where(Case.status == status)
    if species in SPECIES:
        statement = statement.where(Case.species == species)
    if area in areas.AREAS:
        statement = statement.where(Case.area == area)
    for term in query_terms(q):
        statement = statement.where(Case.description_normalised.like(f"% {term} %"))
    statement = statement.order_by(Case.created_at.desc()).limit(limit)
    return list(session.exec(statement).all())


def add_sighting(
    session: Session,
    case: Case,
    *,
    area: str,
    note: str = "",
    reporter_name: str = "",
    reporter_phone: str = "",
    photo_bytes: bytes | None = None,
    seen_at: datetime | None = None,
) -> Sighting:
    sighting = Sighting(
        case_id=case.id or 0,
        area=area,
        note=note.strip(),
        reporter_name=reporter_name.strip(),
        reporter_phone=reporter_phone.strip(),
        seen_at=seen_at or clock.now(),
    )
    if photo_bytes:
        sighting.photo = photos.shrink(photo_bytes)
    session.add(sighting)
    session.commit()
    session.refresh(sighting)
    return sighting


def sightings_for(session: Session, case: Case) -> list[Sighting]:
    statement = (
        select(Sighting)
        .where(Sighting.case_id == case.id)
        .order_by(Sighting.created_at.desc())
    )
    return list(session.exec(statement).all())


def mark_reunited(session: Session, case: Case, reunited: bool = True) -> Case:
    case.status = "reunited" if reunited else "missing"
    session.add(case)
    session.commit()
    session.refresh(case)
    return case


def similar_cases(
    session: Session,
    photo_bytes: bytes,
    *,
    species: str = "",
    area: str = "",
    limit: int = 10,
) -> list[tuple[float, Case]]:
    """Rank open cases against a found photo, best first.

    Narrowing before comparing is what makes the shortlist usable: same
    species only, nothing older than MATCH_DAYS, and a small penalty for a
    case in a different area. A human still confirms; nothing merges.
    """
    signature = photos.signature(photo_bytes)
    since = clock.now() - timedelta(days=MATCH_DAYS)
    statement = select(Case).where(Case.status == "missing", Case.created_at >= since)
    if species in SPECIES:
        statement = statement.where(Case.species == species)
    scored: list[tuple[float, Case]] = []
    for case in session.exec(statement).all():
        if not case.photo_signature:
            continue
        score = photos.distance(signature, case.photo_signature)
        if area and case.area != area:
            score += 0.12
        scored.append((score, case))
    scored.sort(key=lambda pair: pair[0])
    return scored[:limit]
