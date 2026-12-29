# Findy

Findy is a lost-and-found board for missing pets in Mumbai. Someone who has lost
a pet posts a photo and the area it was last seen in. Someone who has found one
uploads a photo and gets the ten cases that look closest, best match first.

Live: https://findy-shhg.onrender.com

## What it does

- **Post a case** with a photo, the animal, its colour, the pattern, the area and
  a description. You get a short code (`BAN-004`) and a private link.
- **Search the board** in the words people actually use. `safed billi`, `white
  billu` and `pandhri manjar` all find the same white cat, because a small
  synonym map turns Hindi, Marathi and Hinglish into one searchable form.
- **A poster** at two sizes: 1080x1920 for a WhatsApp status, and 2480x3508 (A4
  at 300 dpi) for a building noticeboard. Both carry a QR code to the case page.
- **Sightings without an account.** Anyone can say they saw the pet. The owner
  sees the sighting and the finder's phone number; the public page never does.
- **A found-photo shortlist.** Upload a photo of a pet you found and get the ten
  closest open cases, ranked, with a closeness figure.
- **A private owner page** at `/c/<token>` with the share links, the poster, every
  sighting, and a button to mark the pet reunited.

## What it deliberately does not do

- No accounts, no logins. The private link is the credential.
- No map and no geocoder. Areas are a fixed list of Mumbai neighbourhoods.
- No video, no speech, no moderation queue, no rate limiting yet. Those are
  written down as the next stages, not pretended.
- No automatic matching. Two records are never merged by a machine: the
  shortlist is a place to start looking, and a person confirms.

## How the photo matching works

`app/photos.py` turns each photo into a short fingerprint: a 64-bit difference
hash of the light/dark pattern, plus a 27-bucket colour histogram. Comparing two
fingerprints is a few lines of arithmetic, needs no API key, and costs nothing
per search.

It is honest about what that is. It ranks photos; it does not identify an animal.
Published cat re-identification work reports 97% accuracy on 69 cats from fixed
cameras, which is not a phone photo at night in Mumbai. The product claim is
"the right photo is in the first ten", not "we found your cat".

To move it up a level, replace `photos.signature()` with a CLIP or SigLIP image
embedding. Nothing else changes: the same string goes in the same column and
`distance()` still ranks.

## Run it locally

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000`. With no `DATABASE_URL` set it uses a SQLite file
next to the code, so there is nothing to install or configure first.

## Run the tests

```powershell
python -m pytest -q
```

64 tests. They cover the health endpoint, the normaliser, the poster at both
sizes, posting and finding a case, the search that maps Hindi words, the privacy
rules (no phone number, no token and no coordinates on a public page), sightings,
the photo ranking, and a check that the Alembic migration and the models still
describe the same tables.

## Deploy

PostgreSQL in production, SQLite locally and in the tests. Same code, because the
models use only portable types.

```bash
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

Two environment variables:

- `DATABASE_URL` - the PostgreSQL connection string.
- `BASE_URL` - the public URL, used inside the poster QR codes.

`render.yaml` describes the Render web service this runs on (free plan, no card).

## Layout

```
app/
  main.py      the routes
  board.py     the queries (create, search, rank, sightings) - no HTTP here
  models.py    the two tables: case and sighting
  photos.py    shrink a photo, fingerprint it, compare two fingerprints
  poster.py    the WhatsApp and A4 poster with a QR code
  normalise.py Hindi/Marathi/Hinglish words to one searchable form
  identify.py  optional: ask an LLM for attributes when a key is configured
  areas.py     the fixed list of Mumbai areas
  clock.py     store UTC, accept IST from the form, show relative times
  db.py        the database connection
  config.py    settings from the environment
alembic/       the migration
templates/     the pages (Jinja2, with HTMX for the live search)
static/        one stylesheet, one vendored htmx.min.js
tests/         the test suite
```

See [DECISIONS.md](DECISIONS.md) for why each of those choices was made, and
what was rejected.
