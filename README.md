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
- **Attributes read off the photo**, not just "cat": coat colour, second colour,
  markings, eye colour, nose colour, ears, body condition, tail, collar. The
  extractor proposes them, the owner confirms or corrects them on their private
  page, and only confirmed attributes appear on the public page or in search.
- **A private owner page** at `/c/<token>` with the share links, the poster, every
  sighting, and a button to mark the pet reunited.

## The first visit after a quiet spell

The free Render instance sleeps after 15 minutes with no traffic. The first
visit after that waits for the container to boot, which is Render's own cost and
typically 30 to 60 seconds; nothing inside this app can remove it.

What the app can do is not add to it, and it no longer does. The startup hook
touches no database, so uvicorn starts accepting connections immediately, and
`/health` answers without opening a connection to Postgres. The expiry sweep,
which used to run at startup, now runs on the first board view after half an
hour, wrapped so a slow database can never turn a page into a 500.

If a visitor does arrive during the boot, Render holds the request until the
instance is ready. A free uptime monitor on `/health` every five minutes keeps
the instance from sleeping at all, which is the only real fix at zero budget.

## Deleting a case, and expiry

A case does not stay on the internet for ever, because a photo of someone's pet
and a stranger's phone number are not things to keep after the person has moved
on.

- **The owner can delete their own case** from their private page, behind a
  confirmation: they type the case code. Deletion removes the case row, the
  photo bytes, every attribute, every sighting, the chat threads and every
  message. Nothing is soft-deleted and nothing is kept in a second table.
- **Cases expire on their own after 120 days.** The owner sees a warning on
  their private page in the last 14 days, with the number of days left. The
  purge runs when the app starts and whenever the board is opened, because a
  free host gives no cron of ours. The window is a judgement call and it is
  argued in DECISIONS.md.
- **Reported conversations** are listed on a private page at `/admin?key=...`,
  which only exists when `ADMIN_KEY` is set in the environment. Without it the
  path returns 404. The page shows every reported thread with its messages, and
  can delete the case behind it.

What is kept after a deletion: nothing. The public link returns 404, the private
link returns 404, the finder's chat link returns 404, and the photo is gone from
the database rather than blanked.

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

## How the attributes are read, and what that costs

`app/attributes.py` is the vocabulary: named fields with a short list of values,
each marked reliable or uncertain. `app/extract.py` fills them, two ways:

- **The default, and the one running on the live site: `extract_local`.** Pillow
  only. It counts how much of the photo is each named colour and what the second
  colour is doing, so it gets coat colour, second colour and "has patches". It
  runs in milliseconds, needs no key, no network and no memory worth counting,
  which matters because the free instance is 512 MB in total. It is honest about
  its own limits: it never proposes eye colour, ear condition or body condition,
  because a colour count cannot see them.
- **The one that can: `extract_with_model`.** A vision model over NVIDIA NIM,
  used only when `NVIDIA_API_KEY` is set. It asks for the same fields as JSON and
  keeps only values in the vocabulary, so a hallucinated answer is dropped
  instead of stored. It is off by default because the free tier needs a key.

Why not CLIP zero-shot, which is the obvious free choice: it is the right shape
(the prompts score the fields directly, no prose to parse) but it is not small
enough to run beside the app on a 512 MB instance with torch behind it. It is the
next step the moment the app moves to a bigger box or the inference moves to its
own service; `extract.py` is one function, so that swap touches nothing else.

Whichever one runs, the rule is the same and it is the point: **a machine never
writes an attribute into the database as truth.** It writes a proposal with a
confidence and its source. The owner confirms, corrects or clears each field on
their private page, and only a confirmed row is public or searchable. That is why
the schema marks chipped ears and body condition as unreliable: those are the
ones a photo hides, so the page says "this is the kind of detail a photo often
hides" next to them.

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
