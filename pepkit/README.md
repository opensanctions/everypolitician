# pepkit

Shared research tools for EveryPolitician jobs. Each developer can run jobs with an
empty cache. The jobs use cadet to read and publish the shared results in cadre.

## Cache

Use `with Cache() as cache:` to open the local SQLite cache in
`~/.pepkit/cache.db`. Set `PEPKIT_DATABASE_URL` to a SQLAlchemy URL such as
`sqlite:////tmp/pepkit.db` or `postgresql+psycopg://localhost/pepkit` to choose
another cache. Use a separate database from cadre. The database must exist for
PostgreSQL. pepkit creates its tables on first use.

Wikidata items are reusable across different batches of requested QIDs. Each
entry holds the latest fetched entity, including its revision. Reads accept items
up to seven days old by default. Pass a shorter or longer `max_age` as a
`timedelta`, or zero duration to bypass all cached items.

## Leadership evidence

`pepkit.leadership.collect` takes Wikidata and SPARQL clients and a mapping
of QIDs to `Body` objects. Each caller supplies a vocabulary of roles, the
properties that identify their holders, accepted P39 qualifiers and any
reviewed office links. The reader discovers dedicated offices in both
directions, rechecks statements on their source items and groups the terms
on each body. Inspect `body.offices` and `body.issues` after collection.
The caller decides jurisdiction, eligibility, alignment and publication.

Jobs using the same cache share per-host request pacing and Retry-After
cooldowns. Query batches split on timeouts. Successful batches are reusable.

## Development

Run `make check` with the development dependencies installed. SQLite runs by
default. Set `PEPKIT_TEST_POSTGRES_URL` to a local PostgreSQL test database
where the test user can create a schema to run the same checks on PostgreSQL.
Each run creates a private schema and removes it afterwards.
