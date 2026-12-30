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

import hmac
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import (
    HTMLResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from PIL import UnidentifiedImageError
from sqlmodel import Session

from app import (  # noqa: F401
    areas,
    attribute_models,
    board,
    chat,
    chat_models,
    clock,
    extract,
    photos,
    ratelimit,
)
from app.config import (
    ADMIN_KEY,
    BASE_URL,
    EXPIRY_WARNING_DAYS,
    PHOTO_MAX_BYTES,
    POST_LIMIT_PER_MINUTE,
    PROJECT_DIR,
)
from app.db import create_db_and_tables, engine, get_session
from app.attributes import fields_for
from app.models import Case
from app.poster import SIZES, render_poster


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Local convenience: create the tables if they are missing.

    The deployed service runs `alembic upgrade head` before it starts, so on
    the live site this does nothing. It exists so a fresh clone runs with one
    command and no migration step.
    """
    create_db_and_tables()
    # A free host has no cron we control, so expiry runs when the app starts and
    # when someone opens the board. Both are cheap: one indexed comparison.
    with Session(engine) as session:
        board.purge_expired(session)
    yield


app = FastAPI(title="Findy", version="1.0.0", lifespan=lifespan)

# One free instance, one process, so an in-memory limit is enough to stop a
# script filling the board or the chat. See app/ratelimit.py for what it is not.
POST_LIMIT = ratelimit.RateLimit(POST_LIMIT_PER_MINUTE)


@app.middleware("http")
async def limit_posts(request: Request, call_next):
    """Refuse a burst of POSTs from one address before reading any of them."""
    if request.method == "POST":
        address = request.client.host if request.client else "unknown"
        if not POST_LIMIT.allow(address):
            return PlainTextResponse(
                "Too many attempts from this connection. "
                "Please wait a minute and try again.",
                status_code=429,
            )
    return await call_next(request)

STATIC_DIR = PROJECT_DIR / "static"
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=str(PROJECT_DIR / "templates"))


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
    board.purge_expired(session)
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
    return RedirectResponse(f"/c/{case.contact_token}", status_code=303)


@app.get("/cases/{code}", response_class=HTMLResponse)
def case_page(
    request: Request,
    code: str,
    posted: str = "",
    session: Session = Depends(get_session),
):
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
        },
    )


@app.get("/cases/{code}/photo.jpg")
def case_photo(code: str, session: Session = Depends(get_session)):
    case = board.get_by_code(session, code)
    if case is None or not case.photo:
        raise HTTPException(status_code=404, detail="No photo")
    return Response(content=case.photo, media_type="image/jpeg")


@app.get("/cases/{code}/poster.png")
def case_poster(
    code: str,
    size: str = "whatsapp",
    session: Session = Depends(get_session),
):
    case = board.get_by_code(session, code)
    if case is None:
        raise HTTPException(status_code=404, detail="No case with that code")
    if size not in SIZES:
        raise HTTPException(status_code=400, detail="Unknown poster size")
    png = render_poster(
        name=case.name,
        area=case.area,
        case_code=case.code,
        case_url=f"{BASE_URL}/cases/{case.code}",
        photo_bytes=case.photo,
        size=size,
    )
    return Response(
        content=png,
        media_type="image/png",
        headers={
            "Content-Disposition": f'inline; filename="findy-{case.code}-{size}.png"'
        },
    )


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


ADMIN_COOKIE = "findy_admin"


def _key_matches(key: str) -> bool:
    """Compare in constant time, so a wrong key gives nothing away by timing."""
    return bool(ADMIN_KEY) and hmac.compare_digest(key, ADMIN_KEY)


def _admin_signed_in(request: Request) -> bool:
    """The key arrives in a cookie, never in the URL.

    A key in a query string ends up in the browser history, in the host's access
    log, and in any link somebody copies out of the address bar. The cookie is
    HttpOnly and scoped to /admin, so a script on the page cannot read it and the
    rest of the site never receives it.
    """
    return _key_matches(request.cookies.get(ADMIN_COOKIE, ""))


@app.get("/admin/login", response_class=HTMLResponse)
def admin_login_form(request: Request):
    """The one place the key is typed. 404 when no key is configured."""
    if not ADMIN_KEY:
        raise HTTPException(status_code=404, detail="Not found")
    return templates.TemplateResponse(request, "admin_login.html", {"error": ""})


@app.post("/admin/login")
def admin_login(key: str = Form("")):
    if not _key_matches(key):
        raise HTTPException(status_code=404, detail="Not found")
    response = RedirectResponse("/admin", status_code=303)
    response.set_cookie(
        ADMIN_COOKIE,
        ADMIN_KEY,
        max_age=8 * 60 * 60,
        httponly=True,
        samesite="lax",
        secure=BASE_URL.startswith("https"),
        path="/admin",
    )
    return response


@app.get("/admin", response_class=HTMLResponse)
def admin(request: Request, session: Session = Depends(get_session)):
    """A private page for reported conversations. 404 unless signed in."""
    if not _admin_signed_in(request):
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
    return templates.TemplateResponse(request, "admin.html", {"rows": rows})


@app.post("/admin/delete/{code}")
def admin_delete(
    request: Request,
    code: str,
    session: Session = Depends(get_session),
):
    if not _admin_signed_in(request):
        raise HTTPException(status_code=404, detail="Not found")
    case = board.get_by_code(session, code)
    if case is None:
        raise HTTPException(status_code=404, detail="No case with that code")
    board.delete_case(session, case)
    return RedirectResponse("/admin", status_code=303)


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
