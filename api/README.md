# cadre

cadre is the system of record behind [EveryPolitician](../README.md): an API that holds
political offices, the people who hold them and when, and the regulations that decide
which of those offices make someone a politically exposed person (PEP). It is named for
the cadres who fill positions.

Programs called jobs write to it, people edit it through the admin pages of
everypolitician.org, and a nightly export turns it into data that
[OpenSanctions](https://www.opensanctions.org/) can publish.

## Why it exists

Governments publish sanctions as lists. Nobody publishes a list of PEPs: whether someone
is one is inferred from the office they hold, and office-holding is documented across
thousands of parliament sites, gazettes and government directories.

cadre therefore tracks offices first and people second. It also holds the regimes that
define PEPs, such as the EU's anti-money-laundering regulation and the FATF
recommendations, mapped rule by rule onto types of position and levels of territory. The
rules say why an office matters, and which offices should exist in a territory, so
coverage can be measured. The strategy behind this is in
[`background.md`](docs/background.md).

## Many jobs, one set of integrity rules

cadre does one thing: it keeps the data coherent. It does not crawl sources, extract
anything or decide that two people are the same. That is the work of jobs: crawlers, LLM
loops, one-off scripts with a human in them. Each holds the rules of its own task and
talks to cadre over HTTP. The integrity rules live in the API, which applies them on every
write, so no job can bypass them.

## The model

The policy side says what counts:

- **Territories**: countries, their subdivisions and international organisations, in a
  tree.
- **Regimes** and their **rules**: which position types, at which levels of territory,
  expose their holders, and for how long after they leave.
- **Body types** and **position types**: the vocabulary that rules refer to.

The data side says what exists:

- **Bodies**: parliaments, ministries, courts, state-owned companies, parties.
- **Positions**: offices, each in the territory that entrusts it and perhaps in a body.
- **Persons**: the people who hold them.
- **Tenures**: one person holding one position for one term.

The decisions behind each are in [`model.md`](docs/model.md).

## How it works

**Records.** A record is an external identifier, a namespace and a key such as
`wikidata`/`Q64`. Jobs write by record, so they never need cadre's own IDs: a key nothing
holds creates a resource, and a known key updates the one that holds it. Merging two
resources moves their records to the survivor, so the old keys keep working.
([`identity.md`](docs/identity.md))

**Facts.** Names, dates and other descriptive values are facts. Each value keeps its
source URL, its author and the kind of source it came from. Sources that disagree stand
side by side. The columns cadre's rules read, such as a label or a date of death, are
picked from the facts. ([`facts.md`](docs/facts.md))

**Tenures.** The same term arrives from several sources, each under a key of its own.
cadre folds two tenures into one when their person and position are the same and their
dates fit. This is the only identity decision it makes itself. A parliament's calendar
can supply the end of a term that a source leaves open.
([`tenures.md`](docs/tenures.md), [`terms.md`](docs/terms.md))

**Exposure.** A position is aligned to a position type, and the rules that apply to it
follow from its type and territory. Under each rule a tenure is `exposed`, `former` or
`lapsed` on a given day. This is computed on every read; there is no PEP flag to maintain.
([`exposure.md`](docs/exposure.md))

**Reconcile.** Before creating something, a job asks "do you know X?" and gets ranked
candidates. cadre proposes, and the job decides. ([`reconcile.md`](docs/reconcile.md))

**Removal.** cadre keeps a person's details while they are alive and hold or have held an
office that matters. Some time after that ends it deletes the details and keeps a
skeleton, so the person is recognised if a source names them again. An admin can restrict a person whose data is
disputed, or suppress one. ([`removal.md`](docs/removal.md))

**Audit log.** Every call that changes something leaves an event with its author, its
content and an optional note saying why. ([`audit_log.md`](docs/audit_log.md))

**Export.** `cadre export` writes persons who are exposed or formerly exposed, with their
tenures and positions, as [FollowTheMoney](https://followthemoney.tech/) statements in
CSV. ([`export.md`](docs/export.md))

## A write, end to end

With a server running and its reference data loaded ([below](#running-it)), and an account
that holds `data-editor`, a job records who was chancellor of Germany:

```bash
API=$CADRE_API_URL/api/1
call() { curl -s -H "Authorization: Bearer $CADRE_API_TOKEN" --json "$@"; }

# Do you know this person?
call '{"names": ["Olaf Scholz"]}' $API/persons/_reconcile

# The office, in Germany and aligned to a type.
call '{"label": "Federal Chancellor of Germany",
       "territory": {"namespace": "rigour", "key": "de"},
       "position_type_code": "government.head"}' \
    -X PATCH $API/positions/r/wikidata/Q4970706

# The person, whose name is a fact with a source.
call '{"facts": {"name": [{"value": "Olaf Scholz", "rank": "web",
                           "source_url": "https://www.wikidata.org/wiki/Q61053"}]}}' \
    -X PATCH $API/persons/r/wikidata/Q61053

# The term, which names both by record.
call '{"person": {"namespace": "wikidata", "key": "Q61053"},
       "position": {"namespace": "wikidata", "key": "Q4970706"},
       "facts": {"startDate": [{"value": "2021-12-08"}],
                 "endDate": [{"value": "2025-05-06"}]},
       "audit": {"note": "Example from the README"}}' \
    -X PATCH $API/tenures/r/my-job/scholz-chancellor
```

Each write answers with the resource, its `id` included. The regimes that apply to the
person, and until when, are then at `GET /persons/{id}/exposure`.

The conventions every resource follows are in the API's own documentation at `/docs`.
Python jobs use [cadet](../cadet/README.md), the client that knows them.

## Who uses it

- **The admin**, at `/admin` on the [site](../site/README.md), is where people search,
  create, edit and merge territories, bodies, positions and persons, look into their
  facts, tenures, exposure and history, read the regimes and manage accounts. It calls the
  API as the signed-in person, whose roles decide what they may do.
- **Jobs**, in [`../jobs/jobs/`](../jobs/jobs/), load the reference data, bring in
  territories, positions and their holders from Wikidata, Wikipedia and mySociety's
  EveryPolitician, and align positions to types.
- **OpenSanctions** is to read the export as its `everypolitician` dataset.

## Status

cadre is in use on a test deployment and still changes quickly, with no promise of
backward compatibility. Not there yet:

- a production deployment;
- splitting a resource that was merged by mistake;
- the public pages of everypolitician.org, which still read from the OpenSanctions API;
- OpenSanctions reading the export: its `everypolitician` dataset still comes from
  mySociety's original files.

## Running it

Python 3.13 or newer, uv and a local Postgres. From `api/`:

```bash
uv sync
source .venv/bin/activate
createdb cadre
make migrate
make serve
```

The API is under `http://localhost:8000/api/1`, its interactive documentation at `/docs`.
Every call needs an account. In a second shell, create one for a job; its secret is shown
once:

```bash
cadre account create --kind job --name local-jobs \
    --role policy-editor --role data-editor
export CADRE_API_URL=http://localhost:8000
export CADRE_API_TOKEN=cadre_...
```

Then load the territories, types and regimes, which everything else refers to:

```bash
cd ../jobs
uv sync
uv run make territory-base
uv run make regime-data
```

`uv run make mysociety-ep` adds the world's national legislators up to 2019, and
`uv run python -m jobs.mysociety_ep DE AD` only those of the countries named. To use the
admin against this server, see the [site's README](../site/README.md).

Two commands keep the data current, both run on a schedule in deployment:

- `cadre reprocess` applies what changes with time or after a merge: statuses, tenures to
  fold, persons to remove, the search index.
- `cadre export <path>` writes the export for today.

### Settings

Read from the environment in `cadre/settings.py`:

| Variable | Meaning |
| --- | --- |
| `CADRE_DATABASE_URL` | The database; a local one named `cadre` by default. |
| `CADRE_HOST`, `CADRE_PORT` | Where the server listens. |
| `CADRE_IAP_AUDIENCES` | The site backends whose signed-in users are accepted. With none, only secrets work. |
| `CADRE_DB_POOL_SIZE`, `CADRE_DB_MAX_OVERFLOW` | Database connections per process. |
| `CADRE_LOG_JSON`, `CADRE_LOG_LEVEL` | How it logs. |

## Development

With `.venv` activated, `make check` runs ruff, mypy and pytest, then the same for
`../cadet/`, which has a `.venv` of its own (`cd ../cadet && uv sync`). CI runs it too.
The tests need a Postgres database named `cadre_test`, or `CADRE_DATABASE_URL` pointing at
another; they drop and rebuild its tables, so never point them at data you want to keep.

`cadre/api` holds the routes, `cadre/logic` the integrity rules as plain functions,
`cadre/model` the tables and `cadre/shapes` what goes over the wire. The working rules are
in [`AGENTS.md`](AGENTS.md).

## Deployment

The deployments are defined in `operations/tf/everypolitician`, beside the site's. CI
builds an image from `develop` and from `main`. The one from `develop` is deployed to
`api.test.everypolitician.org`, which accepts the users of the test site: CI migrates its
database first, then updates the service and the scheduled jobs, `cadre reprocess` hourly
and `cadre export` nightly. The image from `main` is built but not deployed yet.

Each deployment has its own database and user on one Cloud SQL instance, which is reached
only through Cloud SQL connectors, with IAM access as well as the password.

On a new deployment the first person to sign in becomes admin. To choose who that is,
create the account beforehand:

```bash
cadre account create --kind user --name "Jane Doe" --email jane@example.org --role admin
```

## Design documents

The documents in `docs/` record what was decided, why, and what is still open.

| Topic | Documents |
| --- | --- |
| Strategy and aims | [background](docs/background.md), [quality](docs/quality.md) |
| The model | [model](docs/model.md), [identity](docs/identity.md), [facts](docs/facts.md), [tenures](docs/tenures.md), [terms](docs/terms.md), [diplomatic posts](docs/diplo.md) |
| What is derived from it | [exposure](docs/exposure.md), [removal](docs/removal.md), [reconcile](docs/reconcile.md), [export](docs/export.md) |
| The application | [api](docs/api.md), [security](docs/security.md), [audit log](docs/audit_log.md), [logic](docs/logic.md), [stack](docs/stack.md) |
| Around it | [jobs](docs/jobs.md), [admin UI](docs/ui.md) |
