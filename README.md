# Findy

A lost-and-found board for missing pets in Mumbai.

Someone who has lost a pet posts a photo and the area it was last seen in, and
gets a short code and a private link. Someone who has found one uploads a photo
and gets the ten open cases that look closest, best match first. The two sides
talk through the case itself, without either phone number appearing in the
conversation.

**Live: https://findy-shhg.onrender.com**

The app runs on Render's free plan, which puts the instance to sleep after
fifteen minutes with no traffic. The first visit after a quiet spell waits for
it to wake, which Render puts at fifty seconds or more. An uptime check pings
`/health` every five minutes, so in practice it stays up.

The honest framing is the one the app itself uses: a photo shortlist is a place
to start looking, and a person confirms. Nothing here identifies an animal for
certain.

## What works today

- **Post a case** with a photo, the animal, its colour, the pattern, the area and
  a description. You get a readable code (`BAN-004`) and a private owner link.
- **The board**, with search in the words people actually use. `safed billi`,
  `white billu` and `pandhri manjar` all find the same white cat: a small synonym
  map turns Hindi, Marathi and Hinglish into one searchable form, and the feed
  filters by animal, area and missing-or-reunited. Devanagari works too:
  `सफ़ेद बिल्ली` is transliterated to Latin before it reaches the map, so it lands
  on the same words.
- **A found-photo shortlist.** Upload a photo of a pet you have found and get the
  ten closest open cases, ranked, with a closeness figure.
- **Attributes read off the photo**, not just "cat": coat colour, second colour,
  markings, eye colour, nose colour, ears, body condition, tail, collar. A
  machine proposes them, the owner confirms or corrects each one on the private
  page, and only confirmed values appear publicly or in search.
- **Sightings without an account.** Anyone can say they saw the pet, with a photo
  if they have one. The owner sees the sighting and the finder's phone number;
  the public page never does.
- **A chat per case**, between that owner and that finder. Access is by token in
  both directions and no phone number is rendered in the conversation, so the two
  people can arrange a handover without either number being on a page.
- **A poster at two sizes**: 1080x1920 for a WhatsApp status, and 2480x3508 (A4
  at 300 dpi) for a building noticeboard. Both carry a QR code to the case page.
- **A private owner page** at `/c/<token>`: the share links, the poster, every
  sighting, the attribute check, and a button to mark the pet reunited.
- **Deleting a case**, by the owner, behind a confirmation. It removes the case
  row, the photo bytes, every attribute, every sighting, the chat threads and
  every message. Nothing is soft-deleted and nothing is kept in a second table.
- **Expiry after 120 days**, so a photo of someone's pet does not stay on the
  internet for ever. The owner sees a warning with the days left in the last
  fourteen. The purge runs when the app starts and whenever the board is opened,
  because a free host gives us no cron of our own.
- **A page for reports** at `/admin`, behind a key typed once at `/admin/login`.
  It only exists when `ADMIN_KEY` is set in the environment, and returns 404
  without it. The key never travels in a URL: it is kept in an HttpOnly cookie
  scoped to `/admin`, so it stays out of the address bar, the browser history and
  the host's access log. The page lists every reported conversation with its
  messages, and can delete the case behind it.

## How it is built, and why

- **FastAPI** for the routes, **Jinja2** for the pages, and **HTMX** for the one
  place that needs live behaviour (the search that updates the feed as you type).
  HTMX is a single vendored file: there is no build step, no bundler and no
  `node_modules`, so the whole thing deploys as Python and templates.
- **SQLModel** for the tables and **Alembic** for the migrations. The models use
  only portable types, so the same code runs on SQLite locally and PostgreSQL in
  production.
- **PostgreSQL on Neon** for the database and **Render** for the app, both on free
  plans. No card is involved anywhere, which is why the instance sleeps and why
  the app runs one worker.
- **Pillow** for photos and **qrcode** for the poster. Both are imported inside
  the functions that use them, so a health check does not load an image library.

Photos are stored in the database as JPEG bytes, shrunk on upload to a 900-pixel
long edge. That keeps a case to one row and one link, and keeps the deploy to a
single service with no bucket and no credentials.

## Run it locally

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000`. With no `DATABASE_URL` set it uses a SQLite file
next to the code and creates the tables on first start, so there is nothing to
install or configure first. Against PostgreSQL, run the migration once before
starting:

```bash
alembic upgrade head
```

## Run the tests

```bash
python -m pytest -q
```

125 tests. They cover the health endpoint, the normaliser in both scripts, the
poster at both sizes, posting and finding a case, the search that maps Hindi
words and Devanagari, the privacy rules (no phone number, no token and no
coordinates on a public page, and the sighting form saying the owner will see
the finder's number), sightings, the photo ranking, refusing an image that claims
too many pixels, deletion and expiry, the chat's access checks, the admin cookie,
the per-address POST limit, the attribute confirmation, and a check that the
Alembic migration and the models still describe the same tables.

## Deploy

`render.yaml` describes the Render web service: a Python service on the free
plan, `alembic upgrade head && uvicorn app.main:app` as the start command, and
`/health` as the health check.

Three environment variables:

- `DATABASE_URL` - the PostgreSQL connection string.
- `BASE_URL` - the public URL, used inside the poster QR codes and the links.
- `ADMIN_KEY` - optional. Without it the admin page does not exist. Set, you
  sign in once at `/admin/login`.

`BASE_URL` also decides whether the admin cookie is marked `Secure`: it is when
the URL starts with `https`. Two optional limits, both fine at their defaults:

- `POST_LIMIT_PER_MINUTE` - POSTs allowed from one address per minute (default
  30). `0` turns the limit off, which is what the tests do.
- `PHOTO_MAX_PIXELS` - the largest image, in pixels, that the app will open
  (default 50 million, above the 48 MP a phone camera produces).

`NVIDIA_API_KEY` is optional and switches the attribute extractor from local
colour counting to a vision model. See below.

## How the photo matching works

`app/photos.py` turns each photo into a short fingerprint: a 64-bit difference
hash of the light/dark pattern, plus a 27-bucket colour histogram. Comparing two
fingerprints is a few lines of arithmetic, needs no API key, and costs nothing
per search.

It is honest about what that is. It ranks photos; it does not identify an animal.
Published cat re-identification work reports 97% accuracy on 69 cats from fixed
cameras, which is not a phone photo at night in Mumbai. The product claim is "the
right photo is in the first ten", not "we found your cat".

To move it up a level, replace `photos.signature()` with a CLIP or SigLIP image
embedding. Nothing else changes: the same string goes in the same column and
`distance()` still ranks.

## How the attributes are read

`app/attributes.py` is the vocabulary: named fields with a short list of values,
each marked reliable or uncertain. `app/extract.py` fills them, two ways:

- **The default, and the one running on the live site.** Pillow only. It counts
  how much of the photo is each named colour and what the second colour is doing,
  so it gets coat colour, second colour and "has patches". It runs in
  milliseconds, needs no key and no memory worth counting, which matters because
  the free instance is 512 MB in total. It never proposes eye colour, ear
  condition or body condition, because a colour count cannot see them.
- **The one that can.** A vision model over NVIDIA NIM, used only when
  `NVIDIA_API_KEY` is set. It asks for the same fields as JSON and keeps only
  values in the vocabulary, so a hallucinated answer is dropped instead of
  stored.

Whichever one runs, the rule is the same and it is the point: **a machine never
writes an attribute into the database as truth.** It writes a proposal with a
confidence and its source. The owner confirms, corrects or clears each field, and
only a confirmed row is public or searchable.

## What it does not do

- **No accounts and no logins.** The private link is the credential. Lose it and
  you lose the private page; the public page still works.
- **No notifications.** Nothing emails or texts anyone. The owner checks their
  page, and the finder keeps their chat link.
- **The matching is a fingerprint, not a model**, and the extractor is colour
  counting. Both are explained above, including what would replace them.
- **No map and no geocoder.** Areas are a fixed list of Mumbai neighbourhoods.
- **No moderation queue and no video.** Written down as the next stages in
  `DECISIONS.md`, not pretended here. The only rate limiting is a per-address cap
  on POSTs, which stops a script filling the board and nothing more.
- **One worker.** The free instance runs a single uvicorn worker, so one slow
  request delays the others. Rendering a poster is the slowest thing the app
  does.
- **No automatic merging.** Two records are never joined by a machine. The
  shortlist is a place to start looking and a person confirms.

## Layout

```
app/
  main.py      the routes
  board.py     the queries (create, search, rank, sightings) - no HTTP here
  models.py    the two tables: case and sighting
  photos.py    shrink a photo, fingerprint it, compare two fingerprints
  poster.py    the WhatsApp and A4 poster with a QR code
  normalise.py Hindi/Marathi/Hinglish words, Devanagari included, to one form
  attributes.py the attribute vocabulary, and which fields a photo can be trusted on
  extract.py   propose attributes from a photo (colour counting, or a vision model)
  chat.py      the per-case conversation
  areas.py     the fixed list of Mumbai areas
  clock.py     store UTC, accept IST from the form, show relative times
  db.py        the database connection
  config.py    settings from the environment
  ratelimit.py a per-address cap on POSTs, in memory
alembic/       the migrations
templates/     the pages (Jinja2, with HTMX for the live search)
static/        one stylesheet, one vendored htmx.min.js
tests/         the test suite
.github/       the workflow that runs the tests on every push
```

## Why it is shaped this way

Every choice above has an argument behind it, including the ones that were
rejected: why a token instead of an account, why 120 days, why a colour count
instead of CLIP, why the attribute confirmation exists at all. They are written
down in [DECISIONS.md](DECISIONS.md).
