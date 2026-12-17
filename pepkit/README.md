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

## Reference data

Use `refdata_path("terms.csv")` from `pepkit.refdata` to open a file in the
monorepo's [`data/`](../data/README.md) directory. Set `PEPKIT_REFDATA_PATH` to read
another copy. A missing directory or file raises `MissingRefData`.

## Wikidata

`pepkit.wikidata` exports the core: `WikidataClient` fetches items in batches
through the cache, `Item` and `Claim` read the entity JSON at its stated ranks and
precision, `SparqlClient` runs cached SELECT queries against WDQS or QLever, and
`pick_label` and `languages` keep text in the languages cadre accepts. Create the
clients once per run and pass them to the research modules below.

## Wikidata appointment research

* `pepkit.wikidata.orgs` provides organisation evidence, country and subclass queries,
  and bounded ownership and parent traversal. `Organisation.evidence()`
  returns the source claims with their qualifiers, dates and references.
* `pepkit.wikidata.positions` distinguishes generic titles from specific offices.
  Callers supply a `Roles` vocabulary, including appointment properties,
  allowed refinements and reviewed links to specific offices.
* `pepkit.wikidata.tenures` collects evidence from an organisation, a person or a
  position. Pass the same Wikidata and SPARQL clients throughout a run.
  A resolver takes an item and returns a fresh `Body` for organisations
  understood by the caller, or `None` to leave a lead.

```python
from pepkit.wikidata.tenures import from_organisation, from_person, from_position

result = from_organisation(wd, service, body)
for term in result.appointments():
    print(term.holder.qid, term.position.role.title, term.key, term.reference)

one_person = from_person(wd, service, person_item, resolve)
one_office = from_position(wd, service, office_item, resolve)
```

For a batch, `collect(wd, service, bodies)` accepts a mapping of QIDs to
fresh bodies, populates their offices and returns a `Research` result.
Inspect the leads and issues on each body as well as the result's leads
and skipped claims. A person lookup only expands the subject's own terms.
`comparisons(position)` describes pairs of source claims. The caller owns
publication policy and the destination determines tenure identity.

Jobs using the same cache share per-host request pacing and Retry-After
cooldowns. Query batches split on timeouts. Successful batches are reusable.

## Development

Run `make check` with the development dependencies installed. SQLite runs by
default. Set `PEPKIT_TEST_POSTGRES_URL` to a local PostgreSQL test database
where the test user can create a schema to run the same checks on PostgreSQL.
Each run creates a private schema and removes it afterwards.
