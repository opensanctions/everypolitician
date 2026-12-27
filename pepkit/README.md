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
up to 20 days old by default. Pass a shorter or longer `max_age` as a
`timedelta`, or zero duration to bypass all cached items.

## Models

`pepkit.llm` puts typed questions to language models through pydantic_ai. Reach for it
whenever a job needs a model, so that answers are cached and calls run in parallel.

```python
from pepkit.llm import Failure, Inference, Question, Task

task = Task("birthplace", INSTRUCTIONS, Birthplace, "anthropic:claude-sonnet-5-5")
with Cache() as cache, Inference(cache) as llm:
    for answer in llm.ask_all(
        task, [Question(qid, text) for qid, text in texts.items()]
    ):
        if not isinstance(answer, Failure):
            print(answer.id, answer.output)
```

* Collect the questions of a stage and ask them together. Answers arrive in any order;
  match them by `id`.
* An answer is reused until its model, settings, instructions, output type or prompt
  changes. Set `max_age` on a task whose answer depends on anything else.
* A question that fails is yielded as a `Failure` and asked again on the next run.
* `pick_all` has a model choose one candidate or none from shortlists, for aligning or
  matching what cadre's reconcile found.
* `task.note` names the model and prompt version for the audit note of a write.

Each provider reads its API key from its usual variable, such as `ANTHROPIC_API_KEY`.

## Wikipedia

`WikipediaClient(cache, http).fetch_article("en", title)` in `pepkit.wikipedia` returns
an `Article`, or `None` if the page doesn't exist. Its `text` keeps the headings, prose,
infobox and succession boxes, but not infoboxes filled from Wikidata, and `revision_url` cites the revision that was read.
`category` and `links` list the articles in a category tree or linked from a list, with
their Wikidata items.

Articles and listings are reused for 30 to 60 days, depending on the title so that they
don't all expire at once. Requests send `FTM_USER_AGENT`, and share one request budget
with Wikidata, as Wikimedia limits a client across all its sites.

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
For many offices whose bodies are not known, find people with `holders_for` and pass
offices and people to `read_holders`. `comparisons(position)` describes pairs of source claims. The caller owns
publication policy and the destination determines tenure identity.

Jobs using the same cache share per-host request pacing and Retry-After
cooldowns. Query batches split on timeouts. Successful batches are reusable.

## Matching and typing

`pepkit.resolve` finds the bodies and positions that a source means in cadre, or plans to
add them. Reach for it in any job that has names, or ids that cadre may not know yet. It
settles the territory, then the body, then the position, and has a model decide where a
search leaves a choice. Only certain matches are used: a double can be merged later, a wrong
match can't be taken apart.

```python
from pepkit.resolve import BodyMention, OfficeMention, Resolver, Source

source = Source("my-register", "my_job", "What only this source knows.")
bank = BodyMention("Bank Ċentrali ta' Malta", territory="Malta")
office = OfficeMention("Governor", body=bank, territory="Malta", url=url)
plan = Resolver(client, llm, model, source).resolve([office])
print(plan.of(office).status)  # found, new, none or open
plan.write(client)
```

- `Mention.id` is the source's own identifier. Two identifiers are never one thing, and
  nothing is matched that another entry of the source already has.
- `Source(descriptive=True)` is for sources whose entries are records with a label of their
  own, such as Wikidata. What cadre lacks is taken as it stands, without a type. Otherwise a
  model names and types it, and drops what is no body.
- `Plan.write` stores names. A job with more facts writes them itself from `plan.of`, with
  `note` for the audit log.

`Aligner` gives a type to what cadre already holds, choosing from every type. Align bodies
before the positions in them.

## Publishing to cadre

`pepkit.cadre` turns Wikidata research into cadre records and writes them
through cadet. Every job opens its cadre client with
`pepkit.cadre.client.connect()`, which reads `CADRE_API_URL` and
`CADRE_API_TOKEN`; a Wikidata job opens it together with the cache and Wikidata
clients through `session(refresh)`. The account needs `data-viewer` for previews
and also `data-editor` to publish. The server needs the territories and types
from the `territory_base` and `regime_data` jobs.

cadre serves concurrent requests, so a job with many writes that don't depend on
each other can send them through `pepkit.parallel.parallel_map(fn, items)`, 20 at
a time by default. `connect(cache=cache, interval=...)` paces a gentler run
across all jobs sharing the cache.

* `pepkit.cadre.facts` builds a record's facts with their citations, and
  `write_record` refreshes a record, retiring only this job's stale facts.
* `pepkit.cadre.person` and `pepkit.cadre.terms` describe people, positions and
  tenures from their Wikidata items and statements.
  A tenure also gets the dates of the legislative term, else the cabinet, that its
  statement names, the date of the election, and the role of someone who stood in.
* `pepkit.cadre.publish` plans a body with its positions, people and tenures
  against what cadre holds, and `office_record` plans a standalone office.
  `prepare_person` and `prepare_tenure` plan one holder and one term of any office. It files
  diplomats under the state that sends them, which `pepkit.wikidata.diplomacy` tells from
  the one that receives them. A session loads that once, as `session.diplomacy`.
* `pepkit.cadre.report` researches, plans and reports a set of bodies, publishing
  them unless it is a dry run. `pepkit.cadre.evidence` writes the research reports.
* `pepkit.cadre.territories` matches countries and their subdivisions to cadre
  territories.

Each job owns its command line and loop. Role vocabularies for parties, SOEs and
international organisations come from `vocabulary(kind)` in
`pepkit.wikidata.positions`, which reads `data/roles/`.

### Appointment evidence

The reader combines organisation seats, P1308 officeholders, dedicated
and scoped P39 statements, and P108, P463, P1416 or party P102 statements
qualified with a recognised role (P39 or P2868). Bare ties and uncertain
roles are leads. Explicit acting or interim markers require review.
A person holding a generic office needs a clear organisation. A dedicated
office can group evidence from several directions.

`publish_bodies` writes one summary CSV row per record. With an output
directory, `write_evidence` adds a directory of research reports per scope.

| File | How to use it |
| --- | --- |
| organisations.csv | Inspect classification, territory and source relationships. |
| positions.csv | Check roles, office QIDs and proposed alignments. |
| appointments.csv | Inspect each statement, its dates, citation and resolved tenure ID. |
| reconciliation.csv | Compare claims for the same holder and role with observed cadre IDs. |
| leads.csv | Follow up other holders, unresolved links, conflicts and skipped evidence. |
| coverage.csv | Compare source paths, including people and positions unique to one path. |

A shared start month can corroborate service even if one end is missing.
Different days in the same field conflict. Year-only and undated evidence
can remain separate. Only cadre folds new keys. Replaying a known key
updates facts and does not trigger a new fold. Compare source dates even
when two statements already resolve to the same tenure. No job requests
explicit tenure merges. Count distinct tenure IDs across paths because
one stored tenure can have several sources.

### Review and replay

Wikidata imports keep distinct spellings of names, aliases and name parts.
Within each property, compare spellings after FollowTheMoney cleaning. For
an exact match keep only English (`eng`) if available, otherwise only the
multilingual default (`mul`) if available. When neither exists, keep all
supported language tags. A Russian name can still match a `mul` alias.

For birthplaces, descriptions, constituencies and political groups,
each distinct source value gets one translation. English comes first, then
Wikidata's multilingual default (`mul`), then rigour's preferred languages.
Remaining ties use Wikidata language tag order. Reimporting a record retires
surplus translations from the same job and account on that record.

Only bodies with publishable terms enter the party and international imports. Both directions
of appointment evidence are retained, including historical terms. Cadre
decides which sources describe the same tenure. QIDs use `wikidata`. The
statement namespaces are `wikidata-party-seat`, `wikidata-io-seat`, `wikidata-soe-seat`,
`wikidata-p39`, `wikidata-p1308` and `wikidata-org-role`. A generated position groups statement records by body and
role. A dedicated office retains its QID.

Inspect review rows for unmapped roles, competing links, imprecise dates
and alignment decisions. Count distinct published tenure IDs for stored terms.
Run another preview with the same inputs to check the resolved IDs. The live
cadre reads use cadet. Source queries and items use pepkit's seven-day cache
and shared cooldowns. Use `--refresh` for fresh source evidence.

## Development

Run `make check` with the development dependencies installed, and cadet
importable (in the monorepo, `PYTHONPATH=../cadet`). SQLite runs by
default. Set `PEPKIT_TEST_POSTGRES_URL` to a local PostgreSQL test database
where the test user can create a schema to run the same checks on PostgreSQL.
Each run creates a private schema and removes it afterwards.
