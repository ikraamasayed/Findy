"""The queries the app makes, kept out of the routes so they can be tested.

Every function here takes a Session and plain values, and returns model
objects. No HTTP, no templates: that is what makes them easy to test.
"""

import secrets
from datetime import datetime, timedelta

from sqlmodel import Session, select

from app import areas, clock, photos
from app.extract import extract_local as photos_local
from app.config import EXPIRY_DAYS, EXPIRY_WARNING_DAYS, MATCH_DAYS

# When the expiry sweep last ran. A free host gives us no cron, so it runs on
# the first board view after this many minutes. Module state is fine: one
# process, one instance, and a missed sweep only means an old row lives a few
# minutes longer.
from app.attribute_models import CaseAttribute
from app.chat_models import ChatMessage, ChatThread
from app.attributes import Proposal, clean_value, fields_for
from app.models import Case, CodeCounter, Sighting
from app.normalise import normalise_case, query_terms

# The expiry sweep is housekeeping, not a request the visitor asked for. It runs
# on the board view at most this often per process, and it never raises.
_PURGE_EVERY_MINUTES = 30
_last_purge: datetime | None = None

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
    """The next readable code for an area: BAN-001, BAN-002, ...

    A number is never given out twice, even after the case that held it is
    deleted. Counting the codes that exist would hand BAN-002 to a new case as
    soon as the old BAN-002 was deleted, and a code is printed on posters, sent
    over WhatsApp and encoded in a QR: a reused code would send someone looking
    for one pet to the photo of another. The counter lives in its own row, so
    deleting a case cannot lower it.
    """
    prefix = areas.code_for(area)
    counter = session.get(CodeCounter, area)
    if counter is None:
        # First run against a board that already has cases: start above the
        # highest number ever used in this area, so nothing existing collides.
        used = session.exec(select(Case.code).where(Case.code.startswith(f"{prefix}-"))).all()
        highest = max((_code_number(code) for code in used), default=0)
        counter = CodeCounter(area=area, last_number=highest)
    counter.last_number += 1
    session.add(counter)
    session.flush()
    return f"{prefix}-{counter.last_number:03d}"


def _code_number(code: str) -> int:
    """The number at the end of BAN-004, or 0 if it is not a number."""
    tail = code.rsplit("-", 1)[-1]
    return int(tail) if tail.isdigit() else 0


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
    attribute: str = "",
    limit: int = 60,
) -> list[Case]:
    """The board's search: words, species, area, missing-or-reunited, attribute."""
    statement = select(Case)
    if status in STATUSES:
        statement = statement.where(Case.status == status)
    if species in SPECIES:
        statement = statement.where(Case.species == species)
    if area in areas.AREAS:
        statement = statement.where(Case.area == area)
    for term in query_terms(q):
        statement = statement.where(Case.description_normalised.like(f"% {term} %"))
    if attribute:
        name, _, value = attribute.partition(":")
        matched = select(CaseAttribute.case_id).where(
            CaseAttribute.confirmed == True,  # noqa: E712 - SQL, not Python
            CaseAttribute.name == name,
            CaseAttribute.value == value,
        )
        statement = statement.where(Case.id.in_(matched))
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


def get_sighting(session: Session, case: Case, sighting_id: int) -> Sighting | None:
    """One sighting, but only if it belongs to this case."""
    sighting = session.get(Sighting, sighting_id)
    if sighting is None or sighting.case_id != case.id:
        return None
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
    # What the found photo itself says, so a confirmed "white coat" on a case
    # can pull it up the list even when the photos look different.
    seen = {p.name: p.value for p in photos_local(photo_bytes)}

    scored: list[tuple[float, Case]] = []
    for case in session.exec(statement).all():
        if not case.photo_signature:
            continue
        score = photos.distance(signature, case.photo_signature)
        if area and case.area != area:
            score += 0.12
        for row in attributes_for(session, case, confirmed=True):
            if seen.get(row.name) and seen[row.name] == row.value:
                score -= 0.03
        scored.append((max(0.0, score), case))
    scored.sort(key=lambda pair: pair[0])
    return scored[:limit]


def save_proposals(session: Session, case: Case, proposals: list[Proposal]) -> None:
    """Store what the extractor read, unconfirmed. Never as truth."""
    for proposal in proposals:
        value = clean_value("animal", proposal.name, proposal.value)
        if not value:
            continue
        exists = session.exec(
            select(CaseAttribute).where(
                CaseAttribute.case_id == case.id,
                CaseAttribute.name == proposal.name,
                CaseAttribute.value == value,
            )
        ).first()
        if exists:
            continue
        session.add(
            CaseAttribute(
                case_id=case.id or 0,
                name=proposal.name,
                value=value,
                confidence=proposal.confidence,
                source=proposal.source,
                confirmed=False,
            )
        )
    session.commit()


def attributes_for(session: Session, case: Case, *, confirmed: bool | None = None):
    statement = select(CaseAttribute).where(CaseAttribute.case_id == case.id)
    if confirmed is not None:
        statement = statement.where(CaseAttribute.confirmed == confirmed)
    return list(session.exec(statement.order_by(CaseAttribute.name)).all())


def confirm_attributes(session: Session, case: Case, answers: dict[str, str]) -> Case:
    """Apply the owner's answers: keep, correct, or clear each attribute.

    `answers` maps a field name to the value the owner chose, or "" to drop it.
    Corrections reuse the proposal row and mark it confirmed, so the record
    keeps what the machine said next to what the person decided.
    """
    allowed = {field.name for field in fields_for("animal")}
    for name, value in answers.items():
        if name not in allowed:
            continue
        cleaned = clean_value("animal", name, value)
        rows = [
            row
            for row in attributes_for(session, case)
            if row.name == name
        ]
        for row in rows:
            session.delete(row)
        if cleaned:
            session.add(
                CaseAttribute(
                    case_id=case.id or 0,
                    name=name,
                    value=cleaned,
                    confidence=1.0,
                    source="owner",
                    confirmed=True,
                )
            )
    session.commit()
    _sync_case_colour(session, case)
    _rebuild_search_text(session, case)
    return case


# The card's short vocabulary is coarser than the attribute vocabulary, so a
# confirmed marking maps onto the nearest word the card already has, or onto
# "unknown" rather than a confident wrong label.
MARKING_TO_PATTERN = {
    "stripes": "tabby",
    "tuxedo": "tuxedo",
    "patches": "unknown",
    "spots": "unknown",
    "socks": "unknown",
    "mask": "unknown",
}


def _sync_case_colour(session: Session, case: Case) -> None:
    """If the owner confirmed a coat colour or markings, the card follows.

    Otherwise the card says "white cat, solid" while the attributes under it say
    grey and stripes, which is the sort of contradiction a person notices and a
    search engine cannot fix.
    """
    changed = False
    for row in attributes_for(session, case, confirmed=True):
        if row.name == "coat_primary" and row.value in COLOURS:
            if case.colour != row.value:
                case.colour = row.value
                changed = True
        if row.name == "markings":
            wanted = MARKING_TO_PATTERN.get(row.value)
            if wanted and case.pattern != wanted:
                case.pattern = wanted
                changed = True
    if changed:
        session.add(case)
        session.commit()


def _rebuild_search_text(session: Session, case: Case) -> None:
    """Fold confirmed attribute words into the searchable text.

    That is what makes "blue eyes" or "fat" find the case with the normal
    search box, without a second search path to keep in step.
    """
    fields = {field.name: field for field in fields_for("animal")}
    words = []
    for row in attributes_for(session, case, confirmed=True):
        if row.value == "none":
            continue
        words.append(row.value.replace("_", " "))
        field = fields.get(row.name)
        if field is not None:
            # The label and the field name too, so "blue eyes" and "chipped
            # ears" find it, not only the bare value.
            words.append(field.label)
        words.append(row.name.replace("_", " "))
    base = normalise_case(case.name, f"{case.description} {case.colour} {case.pattern}", case.species)
    case.description_normalised = _searchable(f"{base} {' '.join(words)}")
    session.add(case)
    session.commit()


def search_by_attribute(session: Session, name: str, value: str, limit: int = 60):
    rows = session.exec(
        select(CaseAttribute).where(
            CaseAttribute.confirmed == True,  # noqa: E712 - SQL, not Python
            CaseAttribute.name == name,
            CaseAttribute.value == value,
        )
    ).all()
    ids = [row.case_id for row in rows]
    if not ids:
        return []
    statement = (
        select(Case)
        .where(Case.id.in_(ids), Case.status == "missing")
        .order_by(Case.created_at.desc())
        .limit(limit)
    )
    return list(session.exec(statement).all())


def delete_case(session: Session, case: Case) -> dict[str, int]:
    """Delete a case and everything that belongs to it.

    This is a real delete, not a hidden flag: the row goes, and with it the
    photo bytes, the attributes, the sightings and the whole chat. Anything
    kept would be a photo of someone's pet, or a stranger's phone number, left
    in a database after the person asked for it to go.
    """
    threads = list(
        session.exec(select(ChatThread).where(ChatThread.case_id == case.id)).all()
    )
    messages = 0
    for thread in threads:
        for message in session.exec(
            select(ChatMessage).where(ChatMessage.thread_id == thread.id)
        ).all():
            session.delete(message)
            messages += 1
        session.delete(thread)

    attributes = list(
        session.exec(
            select(CaseAttribute).where(CaseAttribute.case_id == case.id)
        ).all()
    )
    for attribute in attributes:
        session.delete(attribute)

    sightings = list(
        session.exec(select(Sighting).where(Sighting.case_id == case.id)).all()
    )
    for sighting in sightings:
        session.delete(sighting)

    had_photo = 1 if case.photo else 0
    session.delete(case)
    session.commit()
    return {
        "case": 1,
        "photo": had_photo,
        "attributes": len(attributes),
        "sightings": len(sightings),
        "threads": len(threads),
        "messages": messages,
    }


def days_left(case: Case) -> int:
    """Days until this case is deleted on its own."""
    age = (clock.now() - case.created_at).days
    return max(0, EXPIRY_DAYS - age)


def expiring_soon(case: Case) -> bool:
    return days_left(case) <= EXPIRY_WARNING_DAYS


def maybe_purge(session: Session) -> int:
    """Run the expiry sweep at most every half hour, and never raise.

    This used to run at startup, which put a database query in front of the
    first request on a host that boots a container per cold visit. A visitor
    should never wait for housekeeping, and a database hiccup should never
    turn a page into a 500.
    """
    global _last_purge
    now = clock.now()
    if _last_purge is not None and (now - _last_purge) < timedelta(minutes=_PURGE_EVERY_MINUTES):
        return 0
    _last_purge = now
    try:
        return purge_expired(session)
    except Exception:  # noqa: BLE001 - housekeeping must not break a page
        return 0


def purge_expired(session: Session) -> int:
    """Delete every case past its expiry. Returns how many went."""
    cutoff = clock.now() - timedelta(days=EXPIRY_DAYS)
    expired = list(
        session.exec(select(Case).where(Case.created_at < cutoff)).all()
    )
    for case in expired:
        delete_case(session, case)
    return len(expired)
