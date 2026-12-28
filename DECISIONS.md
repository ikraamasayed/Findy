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

**Where an LLM would go, and why it is deferred.** `normalise_case()` in `app/normalise.py` is the one place to add it. It would handle words the map does not know, such as spelling mistakes or Marathi and Hindi phrases. It is deferred because the map covers the common cases, and an LLM call adds cost, a key and a network dependency before the product is proven.

## What is deliberately not built yet

**No Cassandra, no Elasticsearch, no vector search.** Chosen because at launch the data is small enough for PostgreSQL alone. Each would add a service to run and explain.
- Cassandra would make sense for very high write rates on sightings. Not needed at this scale.
- Elasticsearch would make sense for ranking and fuzzy search across many fields. Postgres full-text covers this stage.
- Vector search (pgvector) is stage two: photo similarity. It needs the pgvector extension, which the Neon and Supabase free tiers include.

## Privacy

**Contact through a token link, never a phone number on a page.** Chosen so a finder can reach the poster without the poster's phone number being visible to strangers or scrapers.

**Areas are a fixed list of Mumbai neighbourhoods.** Chosen so there is no geocoder, no API key and no cost. The public card shows the area name only.
