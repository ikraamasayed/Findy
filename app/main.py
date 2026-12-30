"""FastAPI application entry point.

Run locally:  uvicorn app.main:app --reload

Pages:
  /                       the board, with search and filters
  /cases/new              post a missing pet
  /cases/{code}           the public page for one case
  /cases/{code}/poster    the WhatsApp or A4 poster, as a PNG
  /c/{token}              the private page for the person who posted it
  /found                  upload a photo of a pet you found, get a shortlist
"""

import hashlib
import re
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from PIL import UnidentifiedImageError
from sqlmodel import Session

from app import areas, attribute_models, board, chat, chat_models, clock, extract, photos  # noqa: F401
from app.config import (
    ADMIN_KEY,
    BASE_URL,
    DATABASE_URL,
    EXPIRY_WARNING_DAYS,
    PHOTO_MAX_BYTES,
    PROJECT_DIR,
)
from app.db import create_db_and_tables, get_session
from app.attributes import fields_for
from app.models import Case
from app.poster import SIZES, render_poster


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Start answering immediately. Nothing here touches the database.

    uvicorn does not accept a connection until this yields, so any query in
    here is time a visitor spends waiting behind a database that may itself be
    waking up. On a free host that is the difference between "starting" and an
    error page. Tables come from `alembic upgrade head` in the start command;
    only the local SQLite file is created here, which is a file operation and
    not a network call.
    """
    if DATABASE_URL.startswith("sqlite"):
        create_db_and_tables()
    yield


app = FastAPI(title="Findy", version="1.0.0", lifespan=lifespan)

STATIC_DIR = PROJECT_DIR / "static"
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=str(PROJECT_DIR / "templates"))

# The board keeps two small lists in the visitor's own browser: the case codes
# posted from this device, and the cases this browser tapped "keeping an eye
# out" on. Codes only - never a contact token - so a shared phone cannot open
# somebody's private page from a cookie.
MINE_COOKIE = "findy_mine"
WATCHED_COOKIE = "findy_watched"
_COOKIE_LIMIT = 30
_COOKIE_AGE = 60 * 60 * 24 * 365


def _cookie_list(request: Request, name: str) -> list[str]:
    raw = request.cookies.get(name, "")
    return [item for item in raw.split(",") if item][:_COOKIE_LIMIT]


def _remember(response, name: str, values: list[str]) -> None:
    response.set_cookie(
        name,
        ",".join(values[-_COOKIE_LIMIT:]),
        max_age=_COOKIE_AGE,
        httponly=True,
        samesite="lax",
        secure=BASE_URL.startswith("https"),
    )




def _ago(moment: datetime) -> str:
    """'3 hours ago', for the cards. Plain words, no library."""
    seconds = int((clock.now() - moment).total_seconds())
    if seconds < 60:
        return "just now"
    for size, word in ((60, "minute"), (3600, "hour"), (86400, "day")):
        if seconds < size * 60 or size == 86400:
            count = max(1, seconds // size)
            return f"{count} {word}{'s' if count != 1 else ''} ago"
    return "a while ago"


templates.env.filters["ago"] = _ago


def _read_photo(upload: UploadFile | None) -> bytes | None:
    """Read an upload and check it really is an image we can shrink."""
    if upload is None or not upload.filename:
        return None
    raw = upload.file.read(PHOTO_MAX_BYTES + 1)
    if len(raw) > PHOTO_MAX_BYTES:
        raise ValueError("That photo is too big. Please use one under 8 MB.")
    if not raw:
        return None
    try:
        return photos.shrink(raw)
    except (UnidentifiedImageError, OSError):
        raise ValueError("That file is not a photo we can read. Try a JPG or PNG.")


@app.get("/health")
def health() -> dict:
    """Liveness check: returns OK without touching the database."""
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def index(
    request: Request,
    q: str = "",
    species: str = "",
    area: str = "",
    status: str = "missing",
    attribute: str = "",
    session: Session = Depends(get_session),
):
    board.maybe_purge(session)
    cases = board.search_cases(
        session, q=q, species=species, area=area, status=status, attribute=attribute
    )
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "cases": cases,
            "q": q,
            "species": species,
            "area": area,
            "status": status,
            "areas": areas.AREAS,
            "species_list": board.SPECIES,
            "attribute": attribute,
            "watched": set(_cookie_list(request, WATCHED_COOKIE)),
            "stories": cases[:14],
        },
    )


@app.get("/cases/new", response_class=HTMLResponse)
def new_case_form(request: Request):
    return templates.TemplateResponse(
        request,
        "new_case.html",
        {
            "areas": areas.AREAS,
            "species_list": board.SPECIES,
            "colours": board.COLOURS,
            "patterns": board.PATTERNS,
            "error": "",
            "values": {},
        },
    )


@app.post("/cases", response_class=HTMLResponse)
def create_case(
    request: Request,
    name: str = Form(""),
    species: str = Form(""),
    colour: str = Form(""),
    pattern: str = Form("unknown"),
    area: str = Form(""),
    description: str = Form(""),
    reporter_name: str = Form(""),
    reporter_phone: str = Form(""),
    last_seen: str = Form(""),
    photo: UploadFile | None = None,
    session: Session = Depends(get_session),
):
    values = {
        "name": name,
        "species": species,
        "colour": colour,
        "pattern": pattern,
        "area": area,
        "description": description,
        "reporter_name": reporter_name,
        "reporter_phone": reporter_phone,
        "last_seen": last_seen,
    }
    problem = ""
    if not name.strip():
        problem = "Please give the pet a name you will recognise, even a nickname."
    elif species not in board.SPECIES:
        problem = "Please choose what kind of animal it is."
    elif colour not in board.COLOURS:
        problem = "Please choose the closest colour."
    elif area not in areas.AREAS:
        problem = "Please choose the area from the list."

    photo_bytes: bytes | None = None
    if not problem:
        try:
            photo_bytes = _read_photo(photo)
        except ValueError as error:
            problem = str(error)

    if problem:
        return templates.TemplateResponse(
            request,
            "new_case.html",
            {
                "areas": areas.AREAS,
                "species_list": board.SPECIES,
                "colours": board.COLOURS,
                "patterns": board.PATTERNS,
                "error": problem,
                "values": values,
            },
            status_code=400,
        )

    seen_at = clock.from_ist(last_seen) or clock.now()

    case = board.create_case(
        session,
        name=name,
        species=species,
        colour=colour,
        pattern=pattern,
        area=area,
        description=description,
        reporter_name=reporter_name,
        reporter_phone=reporter_phone,
        photo_bytes=photo_bytes,
        last_seen_at=seen_at,
    )
    # Read what we can off the photo, and store it as a suggestion. The owner
    # confirms it on the private page; until then it is searchable by nobody.
    if photo_bytes:
        proposals, _used_model = extract.extract(photo_bytes)
        board.save_proposals(session, case, proposals)

    # Straight to the private page, because that is where the share links, the
    # poster and the attribute check are. Losing that link means losing the case.
    response = RedirectResponse(f"/c/{case.contact_token}", status_code=303)
    mine = [code for code in _cookie_list(request, MINE_COOKIE) if code != case.code]
    _remember(response, MINE_COOKIE, mine + [case.code])
    return response


@app.get("/cases/{code}", response_class=HTMLResponse)
def case_page(
    request: Request,
    code: str,
    posted: str = "",
    session: Session = Depends(get_session),
):
    # A poster QR or a WhatsApp link lands here without the board being opened,
    # and expiry is a promise, so the sweep runs here too, before the lookup so
    # a case that has just expired is already gone. It is rate-limited to once
    # every half hour per process, so most visits pay a comparison.
    board.maybe_purge(session)
    case = board.get_by_code(session, code)
    if case is None:
        raise HTTPException(status_code=404, detail="No case with that code")
    return templates.TemplateResponse(
        request,
        "case.html",
        {
            "case": case,
            "areas": areas.AREAS,
            "posted": bool(posted),
            "sighting_count": len(board.sightings_for(session, case)),
            "attributes": board.attributes_for(session, case, confirmed=True),
            "fields_by_name": {field.name: field for field in fields_for("animal")},
            "watched": code in _cookie_list(request, WATCHED_COOKIE),
        },
    )


_POSTER_CACHE: dict[tuple, bytes] = {}
_POSTER_CACHE_LIMIT = 16


def _digest(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()[:20]


def _remember_poster(key: tuple, png: bytes) -> None:
    """Keep a rendered poster in memory. A free instance has one worker and a
    shared CPU; re-rendering 1.4 MB of PNG for every visit costs ten seconds
    that every other request then waits behind."""
    if len(_POSTER_CACHE) >= _POSTER_CACHE_LIMIT:
        _POSTER_CACHE.clear()
    _POSTER_CACHE[key] = png


@app.get("/cases/{code}/photo.jpg")
def case_photo(code: str, session: Session = Depends(get_session)):
    case = board.get_by_code(session, code)
    if case is None or not case.photo:
        raise HTTPException(status_code=404, detail="No photo")
    # A case photo is written once, at posting, and never replaced, and a case
    # code is never reused (see board.next_code), so the photo behind a code is
    # the same photo for ever. Without this header the feed re-downloaded every
    # photo on every visit: five files, about 600 KB, on a phone.
    #
    # Thirty days rather than a year: long enough that a repeat visit downloads
    # nothing, short enough that a mistake in the invariant above cannot show a
    # stranger's pet for a year.
    return Response(
        content=case.photo,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "public, max-age=2592000, immutable",
            "ETag": f'"{_digest(case.photo)}"',
        },
    )


@app.get("/cases/{code}/poster.png")
def case_poster(
    code: str,
    request: Request,
    size: str = "whatsapp",
    session: Session = Depends(get_session),
):
    case = board.get_by_code(session, code)
    if case is None:
        raise HTTPException(status_code=404, detail="No case with that code")
    if size not in SIZES:
        raise HTTPException(status_code=400, detail="Unknown poster size")

    key = (
        case.code,
        size,
        case.name,
        case.area,
        _digest(case.photo or b""),
    )
    etag = f'"{_digest(repr(key).encode())}"'
    headers = {
        "Content-Disposition": f'inline; filename="findy-{case.code}-{size}.png"',
        # Ten minutes, not a year: the owner can rename a case, and the poster
        # carries the name. After that the browser revalidates and gets a 304.
        "Cache-Control": "public, max-age=600",
        "ETag": etag,
    }
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)

    png = _POSTER_CACHE.get(key)
    if png is None:
        png = render_poster(
            name=case.name,
            area=case.area,
            case_code=case.code,
            case_url=f"{BASE_URL}/cases/{case.code}",
            photo_bytes=case.photo,
            size=size,
        )
        _remember_poster(key, png)
    return Response(content=png, media_type="image/png", headers=headers)


@app.post("/cases/{code}/sightings")
def post_sighting(
    code: str,
    area: str = Form(""),
    note: str = Form(""),
    reporter_name: str = Form(""),
    reporter_phone: str = Form(""),
    photo: UploadFile | None = None,
    session: Session = Depends(get_session),
):
    case = board.get_by_code(session, code)
    if case is None:
        raise HTTPException(status_code=404, detail="No case with that code")
    if area not in areas.AREAS:
        raise HTTPException(status_code=400, detail="Choose an area from the list")
    try:
        photo_bytes = _read_photo(photo)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    sighting = board.add_sighting(
        session,
        case,
        area=area,
        note=note,
        reporter_name=reporter_name,
        reporter_phone=reporter_phone,
        photo_bytes=photo_bytes,
    )
    # The sighting opens a conversation, so the finder and the owner can talk
    # without either phone number being on a page. The finder keeps this link.
    thread = chat.open_thread(
        session,
        case,
        finder_name=reporter_name,
        finder_phone=reporter_phone,
        first_message=(
            f"I saw {case.name} in {area}."
            + (f" {note.strip()}" if note.strip() else "")
        ),
    )
    return RedirectResponse(f"/chat/{thread.token}", status_code=303)


@app.get("/c/{token}", response_class=HTMLResponse)
def owner_page(
    request: Request,
    token: str,
    session: Session = Depends(get_session),
):
    """The private page: sightings with contact details, and the share links."""
    case = board.get_by_token(session, token)
    if case is None:
        raise HTTPException(status_code=404, detail="This private link is not valid")
    return templates.TemplateResponse(
        request,
        "owner.html",
        {
            "case": case,
            "sightings": board.sightings_for(session, case),
            "base_url": BASE_URL,
            "attributes": board.attributes_for(session, case),
            "proposed": {row.name: row for row in board.attributes_for(session, case)},
            "fields": fields_for("animal"),
            "threads": chat.threads_for_case(session, case),
            "days_left": board.days_left(case),
            "expiry_days": EXPIRY_WARNING_DAYS,
            "last_message": lambda thread: chat.last_message(session, thread),
        },
    )


@app.post("/c/{token}/status")
def owner_status(
    token: str,
    status: str = Form("missing"),
    session: Session = Depends(get_session),
):
    case = board.get_by_token(session, token)
    if case is None:
        raise HTTPException(status_code=404, detail="This private link is not valid")
    board.mark_reunited(session, case, reunited=status == "reunited")
    return RedirectResponse(f"/c/{token}", status_code=303)


@app.post("/c/{token}/attributes")
async def owner_attributes(token: str, request: Request, session: Session = Depends(get_session)):
    """The owner keeps, corrects or clears each proposed attribute."""
    case = board.get_by_token(session, token)
    if case is None:
        raise HTTPException(status_code=404, detail="This private link is not valid")
    form = await request.form()
    answers = {
        field.name: str(form.get(field.name, "") or "")
        for field in fields_for("animal")
        if field.name in form
    }
    board.confirm_attributes(session, case, answers)
    return RedirectResponse(f"/c/{token}#attributes", status_code=303)


@app.get("/chat/{token}", response_class=HTMLResponse)
def finder_chat(request: Request, token: str, session: Session = Depends(get_session)):
    """The finder's side of one conversation. The token is the only credential."""
    thread = chat.thread_by_token(session, token)
    if thread is None:
        raise HTTPException(status_code=404, detail="This chat link is not valid")
    case = session.get(Case, thread.case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="This chat link is not valid")
    return templates.TemplateResponse(
        request,
        "chat.html",
        {
            "thread": thread,
            "case": case,
            "messages": chat.messages_for(session, thread),
            "as_owner": False,
            "post_url": f"/chat/{token}",
            "report_url": f"/chat/{token}/report",
        },
    )


@app.post("/chat/{token}")
def finder_send(
    token: str,
    body: str = Form(""),
    session: Session = Depends(get_session),
):
    thread = chat.thread_by_token(session, token)
    if thread is None:
        raise HTTPException(status_code=404, detail="This chat link is not valid")
    if body.strip():
        chat.add_message(session, thread, body=body, from_owner=False)
    return RedirectResponse(f"/chat/{token}", status_code=303)


@app.post("/chat/{token}/report")
def finder_report(
    token: str,
    note: str = Form(""),
    session: Session = Depends(get_session),
):
    thread = chat.thread_by_token(session, token)
    if thread is None:
        raise HTTPException(status_code=404, detail="This chat link is not valid")
    chat.report_thread(session, thread, note)
    return RedirectResponse(f"/chat/{token}?reported=1", status_code=303)


@app.get("/c/{token}/chat/{thread_token}", response_class=HTMLResponse)
def owner_chat(
    request: Request,
    token: str,
    thread_token: str,
    session: Session = Depends(get_session),
):
    """The owner's side. Both tokens are checked, so a stray thread token fails."""
    case = board.get_by_token(session, token)
    thread = chat.thread_by_token(session, thread_token)
    if case is None or thread is None or thread.case_id != case.id:
        raise HTTPException(status_code=404, detail="This chat link is not valid")
    return templates.TemplateResponse(
        request,
        "chat.html",
        {
            "thread": thread,
            "case": case,
            "messages": chat.messages_for(session, thread),
            "as_owner": True,
            "post_url": f"/c/{token}/chat/{thread_token}",
            "report_url": f"/c/{token}/chat/{thread_token}/report",
            "owner_token": token,
        },
    )


@app.post("/c/{token}/chat/{thread_token}")
def owner_send(
    token: str,
    thread_token: str,
    body: str = Form(""),
    session: Session = Depends(get_session),
):
    case = board.get_by_token(session, token)
    thread = chat.thread_by_token(session, thread_token)
    if case is None or thread is None or thread.case_id != case.id:
        raise HTTPException(status_code=404, detail="This chat link is not valid")
    if body.strip():
        chat.add_message(session, thread, body=body, from_owner=True)
    return RedirectResponse(f"/c/{token}/chat/{thread_token}", status_code=303)


@app.post("/c/{token}/chat/{thread_token}/report")
def owner_report(
    token: str,
    thread_token: str,
    note: str = Form(""),
    session: Session = Depends(get_session),
):
    case = board.get_by_token(session, token)
    thread = chat.thread_by_token(session, thread_token)
    if case is None or thread is None or thread.case_id != case.id:
        raise HTTPException(status_code=404, detail="This chat link is not valid")
    chat.report_thread(session, thread, note)
    return RedirectResponse(f"/c/{token}/chat/{thread_token}?reported=1", status_code=303)


@app.post("/c/{token}/delete")
def owner_delete(
    request: Request,
    token: str,
    confirm: str = Form(""),
    session: Session = Depends(get_session),
):
    """Delete the case, its photo, its attributes, its sightings and its chat.

    The owner has to type the case code, so a stray click cannot do this.
    """
    case = board.get_by_token(session, token)
    if case is None:
        raise HTTPException(status_code=404, detail="This private link is not valid")
    if confirm.strip().upper() != case.code.upper():
        raise HTTPException(
            status_code=400, detail="Type the case code to confirm the deletion"
        )
    board.delete_case(session, case)
    return templates.TemplateResponse(request=request, name="deleted.html", context={})


def _admin_allowed(key: str) -> bool:
    return bool(ADMIN_KEY) and key == ADMIN_KEY


@app.get("/admin", response_class=HTMLResponse)
def admin(
    request: Request,
    key: str = "",
    session: Session = Depends(get_session),
):
    """A private page for reported conversations. 404 unless the key matches."""
    if not _admin_allowed(key):
        raise HTTPException(status_code=404, detail="Not found")
    reported = chat.reported_threads(session)
    rows = []
    for thread in reported:
        case = session.get(Case, thread.case_id)
        rows.append(
            {
                "thread": thread,
                "case": case,
                "messages": chat.messages_for(session, thread),
            }
        )
    return templates.TemplateResponse(
        request,
        "admin.html",
        {"rows": rows, "key": key},
    )


@app.post("/admin/delete/{code}")
def admin_delete(
    code: str,
    key: str = Form(""),
    session: Session = Depends(get_session),
):
    if not _admin_allowed(key):
        raise HTTPException(status_code=404, detail="Not found")
    case = board.get_by_code(session, code)
    if case is None:
        raise HTTPException(status_code=404, detail="No case with that code")
    board.delete_case(session, case)
    return RedirectResponse(f"/admin?key={key}", status_code=303)


@app.get("/found", response_class=HTMLResponse)
def found_form(request: Request):
    return templates.TemplateResponse(
        request,
        "found.html",
        {"areas": areas.AREAS, "species_list": board.SPECIES, "error": ""},
    )


@app.post("/found", response_class=HTMLResponse)
def found_match(
    request: Request,
    area: str = Form(""),
    species: str = Form(""),
    photo: UploadFile | None = None,
    session: Session = Depends(get_session),
):
    """Upload a photo of a pet you found and get the ten closest open cases."""
    board.maybe_purge(session)
    problem = ""
    matches: list[tuple[float, Case]] = []
    try:
        photo_bytes = _read_photo(photo)
    except ValueError as error:
        photo_bytes, problem = None, str(error)
    if not problem and not photo_bytes:
        problem = "Please add a photo of the pet you found."
    if not problem:
        matches = board.similar_cases(
            session, photo_bytes, species=species, area=area, limit=10
        )
    if problem:
        return templates.TemplateResponse(
            request,
            "found.html",
            {
                "areas": areas.AREAS,
                "species_list": board.SPECIES,
                "error": problem,
            },
            status_code=400,
        )
    return templates.TemplateResponse(
        request,
        "matches.html",
        {"matches": matches, "area": area, "species": species},
    )


@app.post("/cases/{code}/watch", response_class=HTMLResponse)
def watch_case(
    request: Request,
    code: str,
    session: Session = Depends(get_session),
):
    """Tap the heart. A count, nothing else: the board never learns who you are.

    The browser remembers its own tap in a cookie, so the same visitor toggles
    rather than piling on, and can take it back.
    """
    case = board.get_by_code(session, code)
    if case is None:
        raise HTTPException(status_code=404, detail="No case with that code")

    watched = _cookie_list(request, WATCHED_COOKIE)
    if code in watched:
        watched.remove(code)
        case.watchers = max(0, (case.watchers or 0) - 1)
    else:
        watched.append(code)
        case.watchers = (case.watchers or 0) + 1
    session.add(case)
    session.commit()
    session.refresh(case)

    response = templates.TemplateResponse(
        request,
        "_actions.html",
        {"case": case, "watched": code in watched},
    )
    _remember(response, WATCHED_COOKIE, watched)
    return response


@app.get("/me", response_class=HTMLResponse)
def me(request: Request, session: Session = Depends(get_session)):
    """The cases posted from this browser, as a profile.

    Only case codes are kept, so this page shows the public side of each case.
    Managing one still needs the private link the owner was given.
    """
    mine = [case for code in _cookie_list(request, MINE_COOKIE) if (case := board.get_by_code(session, code))]
    return templates.TemplateResponse(
        request,
        "me.html",
        {"cases": mine, "count": len(mine)},
    )


@app.get("/chats", response_class=HTMLResponse)
def chats_page(request: Request, error: str = ""):
    return templates.TemplateResponse(request, "chats.html", {"error": error})


@app.post("/chats")
def chats_open(link: str = Form("")):
    """Take a private or chat link someone saved and go straight there.

    Only the two shapes this app hands out are accepted, so a pasted URL can
    never send a visitor to another site.
    """
    match = re.search(r"/(c|chat)/([A-Za-z0-9_-]{4,64})", link.strip())
    if not match:
        return RedirectResponse("/chats?error=1", status_code=303)
    return RedirectResponse(f"/{match.group(1)}/{match.group(2)}", status_code=303)


@app.get("/c/{token}/sightings/{sighting_id}/photo.jpg")
def sighting_photo(
    token: str,
    sighting_id: int,
    session: Session = Depends(get_session),
):
    """A photo that came with a sighting, for the owner of that case only.

    Sightings arrive with a photo more often than not, and until now the owner
    was told a photo existed and could not see it. The token is the same private
    key that opens the owner page, and the sighting must belong to that case.
    """
    case = board.get_by_token(session, token)
    if case is None:
        raise HTTPException(status_code=404, detail="This private link is not valid")
    sighting = board.get_sighting(session, case, sighting_id)
    if sighting is None or not sighting.photo:
        raise HTTPException(status_code=404, detail="No photo with that sighting")
    return Response(
        content=sighting.photo,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "private, max-age=600",
            "ETag": f'"{_digest(sighting.photo)}"',
        },
    )
