# Decisions

Each entry says what was chosen, why, and what was rejected. Read this before the interview.

## Stack

**Python 3.11 with FastAPI.** Chosen because the spec asks for it, and because FastAPI makes the routes and input checks visible in one file. Rejected: Django (more built-in machinery to explain for a first project), Flask (fine, but FastAPI gives input validation for free).

**Jinja2 templates with HTMX, no React, no build step.** Chosen because pages are rendered on the server and HTMX adds small updates (for example, "I saw this pet") without a JavaScript build. Rejected: React (needs a build step, a second language to maintain, and more to explain).

**PostgreSQL with SQLModel and Alembic.** Chosen because Postgres full-text search is built in and free. SQLModel gives one class per table (data and validation). Alembic keeps schema changes in versioned files. Rejected: SQLite (fine for a demo, but the spec asks for Postgres, and the same code should run in production).

**Local disk for photos in development, Cloudinary in production.** Chosen so development needs no account. Cloudinary is free and gives image resizing. Rejected: storing photos in the database (large rows, slow pages).

## Data model

**Two tables only: `case` and `sighting`.** Chosen because the product needs nothing more yet. Contact goes through a private link (`contact_token`), so there is no message table. Rejected: a messages table now (more code and more privacy risk to get right in stage one).

**Exact location (`lat`, `lon`) is stored, never shown.** Chosen so the poster and the finder can see where a sighting happened. The public pages show only the area name. Templates never render `lat`, `lon` or `contact_token`, and tests check this.

## Search and the normaliser

**A synonym map plus Postgres full-text search over `description_normalised`.** The normaliser maps "safed" to "white" and "billi" to "cat", removes punctuation, and sorts the words so order does not matter. The species is added to the stored text, so "cat" finds a case whose description says only "billu, white". Chosen because it is free, runs offline, and can be explained line by line. Rejected for stage one: an LLM call (costs money, needs a key, and is harder to explain and test).

**Devanagari is transliterated into Latin, not mapped word by word.** A case saved as "safed billi" and a search typed as "सफ़ेद बिल्ली" must meet in the same place, so Devanagari text is converted to Latin at the point it is read, and the one synonym map handles both. Chosen over keeping a second, hand-maintained Devanagari word list: two lists drift, and the map would have to grow two entries for every new word. The transliteration is `indic_transliteration` (ITRANS), followed by two small folds: an anusvara becomes "n", and a word-final short "a" is dropped, which is the schwa deletion a Hindi speaker does when writing in Latin letters. Rejected: `unidecode` and `anyascii`, which are smaller and pure Python but render "सफ़ेद" as "sphed" because they drop the inherent vowel between two consonants, so the one test that matters ("white cat" typed in Devanagari) fails. The cost of the choice is real and worth knowing: the package ships a compiled core and pulls three dependencies, where the rest of the app has none it does not need.

**Where an LLM would go, and why it is deferred.** `normalise_case()` in `app/normalise.py` is the one place to add it. It would handle words the map does not know, such as spelling mistakes or Marathi and Hindi phrases. It is deferred because the map covers the common cases, and an LLM call adds cost, a key and a network dependency before the product is proven.

## What is deliberately not built yet

**No Cassandra, no Elasticsearch, no vector search.** Chosen because at launch the data is small enough for PostgreSQL alone. Each would add a service to run and explain.
- Cassandra would make sense for very high write rates on sightings. Not needed at this scale.
- Elasticsearch would make sense for ranking and fuzzy search across many fields. Postgres full-text covers this stage.
- Vector search (pgvector) is stage two: photo similarity. It needs the pgvector extension, which the Neon and Supabase free tiers include.

## Privacy

**Contact through a token link, never a phone number on a page.** Chosen so a finder can reach the poster without the poster's phone number being visible to strangers or scrapers.

**Areas are a fixed list of Mumbai neighbourhoods.** Chosen so there is no geocoder, no API key and no cost. The public card shows the area name only.

## Stage two: the board itself

The first stage was the skeleton, the normaliser and the poster. This is the rest
of it, and the choices that came with it.

**Two tables, and the queries in `app/board.py`.** Routes stay thin: they check
the form, then call one function that does one thing. That split is what makes
the search, the ranking and the sightings testable without an HTTP client.

**Photos in the database, not object storage.** A photo is shrunk to 900 px on
its long edge (about 100 KB) and stored as a BLOB on the case row. Rejected:
Cloudflare R2 or S3, because R2 asks for a payment method even inside its free
allowance, and a free host gives no persistent disk. What this costs: about
6,000 photos fit in a 1 GB database. What it buys: one service to run, one
backup, and no second set of credentials. The threshold to split is written
down: when photos pass a few thousand, they move to object storage and the row
keeps only the key.

**Fingerprints, not CLIP, for the shortlist.** A 64-bit difference hash plus a
27-bucket colour histogram, both computed with Pillow on our own machine.
Rejected: a hosted embedding model, because it needs a key, a network call per
upload and money per call, before the product is proven. The honest limit is in
the README: it ranks photos, it does not identify an animal. `signature()` is
one function, so swapping in CLIP later is one function.

**Rank inside a narrow world.** Only the same species, only the last 45 days,
and a small penalty for a case in a different area. That narrowing does most of
the work that "accuracy" would otherwise have to do, and it costs nothing.

**Nothing merges automatically.** The shortlist shows ten cards with a closeness
figure. A person opens one and sends a sighting. Rejected: an automatic match
notification, because telling a stranger their dead cat has been found is the
one mistake this product cannot make.

**A fixed list of Mumbai areas instead of a map.** No geocoder, no API key, no
cost, and the public page only ever shows a name. `lat` and `lon` columns exist
for the poster's future map, and no template renders them; a test enforces that.

**The private link is the credential.** No accounts, no passwords, no email
verification. Rejected: sign-in, because the person who lost a pet at 11 pm will
not verify an email before posting. What this costs: anyone holding the link can
see the sightings, so the link is shown once, on the private page, and the public
page never contains it.

**SQLite locally and in the tests, PostgreSQL in production.** The models use
only types that exist in both. Rejected: requiring Postgres to run the tests,
because a test suite that needs a server is a test suite people stop running.
The migration is tested against SQLite and the deployed service runs
`alembic upgrade head`, so the schema path is the same one the tests exercise.

**Alembic, with a test that it still matches the models.** The tests build tables
from the models for speed; the deploy builds them from the migration. If those
drift, the deploy breaks in a way no other test would catch, so
`tests/test_migrations.py` compares the two column by column.

**Time is stored in UTC, entered in IST, shown as "3 hours ago".** One rule at
the edges instead of a guess in the middle. `app/clock.py` is the only place
that knows Mumbai is UTC+5:30.

**What is still not built, on purpose:** rate limiting, a moderation queue, an
alert when a sighting lands near a case, video, and the missing-persons side.
Each is a stage in the plan, not an oversight.

## Stage three: attributes, and who is allowed to believe them

**A fixed vocabulary, not a caption.** The obvious build is "ask a model to
describe the pet and store the sentence". Rejected: a sentence cannot be
filtered, counted or corrected field by field, and a model that writes "a little
anxious" has given the owner nothing to confirm. Instead there are named fields
with short lists of values, so `eyes=blue` is a row that search can find and the
owner can change with one tap.

**Every field says how far a photo can be trusted for it.** Eye, nose and coat
colour are marked reliable; chipped ears, body condition and tail are marked
uncertain, and the owner's page says so next to them. That is the difference
between a tool and a confident liar.

**The extractor that runs is the boring one.** Pillow colour counting: no key, no
network, milliseconds, and it fits in the free instance's 512 MB. It reads coat
colour and markings and refuses to guess the rest. Rejected for now: CLIP
zero-shot (right shape, but torch plus weights does not fit beside the app on
this box) and a hosted VLM (needs a key). Both are one function away, and
`extract.py` is written so either can replace it.

**Proposals are stored unconfirmed, and confirmation is the only gate.** The
model's guess and the owner's answer live in the same table, distinguished by
`source` and `confirmed`. Search, the public page and the photo shortlist all read
only `confirmed=True`. A wrong guess costs the owner one dropdown, not a stranger
being told the wrong animal was found.

**Confirmed attributes are folded into the normalised search text.** So "blue
eyes" finds the case through the same box as "safed billi", instead of a second
search path that drifts out of step. A structured filter (`?attribute=eyes:blue`)
exists as well, for the shortlist and for later facets.

**People and objects have profiles defined but no pages.** The schema carries
them so it does not have to change later; the UI for a missing person is
deliberately not built, for the legal and trust reasons in the plan document.

## Stage four: deleting, expiring, and the reported page

**Deletion is a real delete.** The obvious cheap version is a `deleted` flag:
one column, nothing to break. Rejected, because the whole point of the button is
that a photo of someone's pet and a finder's phone number stop existing. The
delete removes the case row, its attributes, its sightings, the chat threads and
every message, and a test asserts the photo bytes are gone from the table rather
than blanked.

**120 days, warned 14 days ahead.** A missing pet either turns up within weeks or
the trail goes cold; the board is for the weeks that matter, not an archive. 120
days is long enough for a slow reunion and short enough that the board does not
fill with posts nobody is looking after. The owner sees a countdown on their
private page, and the page says to post again if the pet is still missing, which
is a better outcome than a stale post sitting there. Changing the window is one
environment variable.

**The purge runs on startup and on a board view.** A free host gives no cron we
control, and a background thread in a sleeping instance does not run. Two cheap
indexed queries do the job, and the cost is one comparison per page view.

**The reported page is gated by an environment variable, not by a user.** There
is no account system, so an admin role would be a lie. `ADMIN_KEY` unset means
the route does not answer at all, which is the right default for a public
deployment; set, it lists reported threads with their messages and can delete the
case behind one.

**What this does not solve.** Reports are visible only to whoever holds that key;
there is no queue, no assignment, no audit trail. For a solo project that is
proportionate. The moment someone else moderates, this needs accounts.

## Stage five: hardening

**The admin key is typed once and kept in a cookie.** A key in a query string
travels further than it looks: into the browser history, into the host's access
log, and into any link someone copies out of the address bar. It is now typed at
`/admin/login`, and the answer is an HttpOnly cookie scoped to `/admin`, marked
`Secure` whenever `BASE_URL` is https. Rejected: a real account system (one user,
no signup, no password reset - that is a week of work to protect one page), and
keeping the query string as well (two ways in means the leaky one is never
closed).

**A per-address cap on POSTs, in memory.** One free instance, one process, no
Redis: a dictionary of recent POST times per address stops a script filling the
board, the chat or the report queue. Thirty a minute by default. It is honest
about being a speed bump, not a security boundary: one address is not one person,
and many addresses beat any per-address limit. The checks that actually protect a
case - the code you type to delete it, the owner token, the admin key - are
unchanged. Rejected: a proxy-level limit (nothing to configure on the free plan),
and a database-backed counter (a write on every POST to save a write on every
POST).

**An image is refused on its pixel count, before it is decoded.** Eight megabytes
of upload says nothing about what the image claims: a 40 KB PNG can announce
30000 x 30000 pixels, and opening that needs gigabytes, so the process dies
before any check runs. The size check now sits between `Image.open` and the
first decode. Pillow's own bomb guard fires at 178 megapixels and fires as an
error; ours fires at 50, which is above a 48 MP phone camera, so a real photo
still goes through and the refusal carries a sentence a person can act on.

**The local database is no longer in the repository.** `petboard.db` was
committed early, which means every clone carried someone's cases and every run
wrote into a tracked file. It is untracked and ignored. It is still in the
history, so a clone can still recover old rows; rewriting history to remove it is
a separate job, and not one to do on a repository that is being read by other
people.

**The tests run on every push.** A workflow runs `pytest` on Python 3.11 for
every push and pull request. It is the same command as the README, so a green
run means what the local run means. Rejected: a matrix over several Python
versions (Render pins one, and the suite has no version-specific code), and
deploying from CI (Render already deploys from `main`, and a deploy that only
happens after tests would need a second service to explain).
