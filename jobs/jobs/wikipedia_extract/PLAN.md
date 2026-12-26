---
description: MVP of a job that reads office holders from Wikipedia into cadre, driven by one YAML file per country.
date: 2026-12-26
tags: [wikipedia, llm, extraction, jobs, pepkit, peploop, malta]
---

# wikipedia_extract

Delete this file once the job's README covers what is built.

## Context

peploop reads politicians' Wikipedia articles with a model and writes to Wikidata. Much
of its code exists because Wikidata is a shared, hard-to-undo target. cadre accepts
diverging facts, and positions there are cheap to create and merge. So this is a fresh
job that borrows peploop's reading half and drops its writing half.

Decided:

- Sweeps start from people (categories and list articles). Offices are hints.
- Pilot is Malta: about 424 people in peploop's seed, mostly English articles.
- Evidence goes into `original_value`, the audit note and a CSV report. No cadre change.
- All inference goes through pydantic_ai, with caching in pepkit.

## Pipeline

```
country YAML -> seed -> scope gate -> articles -> extract -> place offices -> verify -> write
```

1. **Seed.** PetScan per category, links per list article. Keep which entries admitted
   each person. People without a QID are kept.
2. **Scope gate.** Drop non-humans, people dead over 5 years or born over 90 years ago,
   from the Wikidata item. Repeat it on the extracted dates. Port of `scope.py`.
3. **Articles.** English and the file's languages, as reduced text with a revision URL.
4. **Extract.** One request per person: names, birth and death dates, gender,
   citizenships, birthplace, positions, each with verbatim quotes. The prompt does *not*
   show what cadre already holds, unlike peploop's: the job diffs facts itself, and
   answers stay cached when cadre changes.
5. **Quote gate.** Plain code, run after the cache. No matching quote, no value.
6. **Place offices.** Group mentions by title and jurisdiction across the whole country,
   then settle each group once: YAML title match, else `reconcile_positions` and a model
   that picks one candidate or none, else create the position untyped for
   `position_alignment`.
7. **Verify.** A second, stronger model reads each person's planned tenures against the
   articles. Only supported ones are written.
8. **Write.** People, positions, then tenures. A dry run unless `--write`.

The job runs **stage by stage over the whole country**, not person by person: each model
stage prepares all its questions, then asks them together. Parallel calls need that now,
and bulk inference will later.

## Country file

`jobs/jobs/wikipedia_extract/data/countries/<cc>.yml`, hand-written, read only by this
job, and validated by a strict pydantic model that refuses unknown keys. The file name
is the rigour territory code.

**What belongs in it:** what a person learned about this country's Wikipedia coverage
and offices that neither cadre nor the code can know.

```yaml
languages: [en, mt]            # articles read, in order; default: English, then rigour's

sweep:
  - category: Presidents_of_Malta
    lang: en
    depth: 0                   # default 1; children hold first ladies and elections
    office: president          # what membership suggests, a hint and never evidence
  - category: Government_ministers_of_Malta
    lang: en
  - article: List_of_members_of_the_parliament_of_Malta,_2026–2031
    lang: en
    office: house_member
  - category: Politiċi_Maltin
    lang: mt
    depth: 2
    exclude: []                # subcategories to prune

offices:
  president:
    position: wikidata:Q796593       # an existing cadre record
  house_member:
    position: wikidata:Q19367406
    titles: [Member of Parliament, MP]   # placed here without asking the model
  attorney_general:                  # no record known: created once an article attests it
    label: {en: Attorney General of Malta}
    type: prosecution.head

ignore:
  titles: []                         # never an office here
  people: {}                         # QID: reason

notes: |                             # country context for the extract and place prompts
  Parliamentary secretaries are junior ministers and are named per portfolio.

rules:                               # only where the country differs from the default
  ended_within_years: 20
```

| Section | Why it earns its place |
|---|---|
| `languages` | Decides cost and recall. rigour's list is a default, not a judgement. |
| `sweep` | Where to look. `office` improves matching, `exclude` fixes bad subtrees. |
| `offices` | Pins the few offices that matter most, and lists expected ones, so a run can report which had no holder. Replaces peploop's `census`. |
| `ignore` | Known traps, each with its reason. |
| `notes` | Prose is the cheapest override: most country quirks are context, not rules. |
| `rules` | A closed set of typed values, no expressions. |

**Rules in the MVP**, defaults in code:

- `ended_within_years` (20): skip tenures that ended earlier.
- `create_offices` (true): turn off where cadre's positions are already complete.
- `undated_tenures` (`current`): keep one without dates only if the article says it is
  held now; `skip` drops them all.

A new rule needs a country that failed without it. A mistake every country could make
is fixed in the code or prompt.

**Left out on purpose**

- Territory hierarchy, predecessor states, position types: cadre and rigour hold them.
- Measured category sizes: each run reports them, so comments don't go stale.
- Verdicts on single tenures: fix those in cadre.
- Words like "incumbent" per language: they belong to a language, not a country.
- State companies and AMLR units (`corp`, `amlr`): other jobs.

**Likely next:** a `positions:` sweep entry that selects cadre positions with no known
holder, and a `units:` one that expands an office over municipalities (Malta's 68 local
councils, of which categories cover only 19 mayors).

Changing `notes` re-asks every person in that country, since it is part of the prompt.

## Writing to cadre

- **Person key:** `wikidata/<QID>`. Without a QID, `wikipedia/<lang>-<page id>`; page ids
  survive renames. Once the page gets a QID, write under it with `same_as` the old key.
  Before creating anyone without a QID, ask `reconcile_persons`; report likely matches
  instead of writing.
- **Position key:** `wikipedia-office/<cc>-<office key>` for offices in the file, else
  `<cc>-<hash of folded title and territory>`. Re-runs reach the same position.
- **Tenure key:** `wikipedia-tenure/<person key>-<position id>-<start, end or "undated">`,
  as first written. Before writing, read the person's tenures on that position:
  - one of ours with compatible dates: reuse its key, so a refined date is an update;
  - exactly one from another source, compatible and agreeing on a start or end year:
    write with `same_as`. cadre itself only folds on a matching month;
  - overlapping but contradictory, or several matches: report, don't write;
  - otherwise create.
- **Facts:** origin `wikipedia_extract`, rank `web`, `source_url` the article revision.
  `write_record` retires this job's stale facts. Tenures that vanish from an article are
  reported and left alone, as `wd_person` does.
- **Evidence:** `original_value` holds the value as the article prints it
  ("6 February 1962"). Keep it short, because cadre exports it. The audit note holds the
  quotes, model and prompt hash. cadre logs no event when a write changes nothing, so
  the CSV is the complete record of a run.

## Shared inference in pepkit

`pepkit.llm` serves this job and its sisters. Two layers, no job knowledge in either.

| Consumer | `ask_all` | `pick_all` |
|---|---|---|
| `wikipedia_extract` | extract, verify | place an office among cadre positions |
| `position_alignment` (built) | through `pick_all` | position type for a position |
| `body_alignment` (planned) | through `pick_all` | body type for a body |
| `position_dedupe` (likely) | optional second reading before a merge | the duplicate among `like` hits, or none |

**`ask_all`: many cached, typed questions**

```python
@dataclass(frozen=True)
class Task[T: BaseModel]:          # what is the same for every question
    name: str                      # "position_alignment", for reports and token totals
    instructions: str
    output: type[T]
    model: str
    settings: ModelSettings | None = None
    max_age: timedelta | None = None    # None: the answer holds until the question changes

@dataclass(frozen=True)
class Question[T]:                 # what differs
    id: str                        # the job's own handle: a QID, a position ref
    prompt: str
    check: Callable[[T], str | None] | None = None

class Inference:                   # one per run, passed in like the other clients
    def __init__(self, cache: Cache, *, concurrency: int = 20, model: Model | None = None): ...
    def ask_all[T](self, task: Task[T], questions: Iterable[Question[T]]
                   ) -> Iterator[Answer[T] | Failure]: ...
    def ask[T](self, task: Task[T], question: Question[T]) -> Answer[T]: ...  # raises on failure

class Answer[T]:                   # id, output, cached, usage
class Failure:                     # id, error
```

- **Plural is the primitive**; `ask` is `ask_all` with one question. A caller hands over
  its questions and cannot tell whether they went out live, in parallel or in bulk.
- Results arrive **as they complete, in any order**, matched by `id`. Each answer is
  cached before it is yielded, so an interrupted run loses only calls in flight.
- One failed question is a `Failure`, not the end of the run, and is never cached.
- Identical questions in one call are asked once.
- The job declares a `Task`; pepkit builds the pydantic_ai `Agent`. The cache key then
  covers everything that shapes the answer (model, settings, instructions, output schema,
  prompt) without reading an agent's private state. `id` is not part of it.
- `check` returns why an answer is unacceptable. It runs on live answers, where it becomes
  a `ModelRetry`, and on cached ones, where a failure asks again. Jobs that would rather
  drop part of an answer, like the quote gate, do so afterwards.
- `task.note` names task, model and prompt hash, ready for cadre's audit note. It replaces
  `prompt_hash()` in `position_alignment`.
- `max_age` is for tasks whose answer depends on more than the prompt, such as one with
  web search. No planned MVP task sets it.

Jobs stay synchronous. Inside, `Inference` runs one asyncio event loop on its own thread
and limits calls in flight with a semaphore. `parallel_map` stays for cadre writes:
pydantic_ai's batching needs an event loop, so calls made from a thread pool would have
to be rewritten to use it.

**`pick_all`: choose one candidate or none**

```python
class Choice(BaseModel):           # code, confidence, reason: today's `Decision`
class Shortlist:                   # id, prompt, codes
def pick_all(llm: Inference, task: Task[Choice], shortlists: Iterable[Shortlist]
             ) -> Iterator[Answer[Choice] | Failure]
```

A thin layer that turns shortlists into questions. It holds the rules every chooser
shares: only a listed code or null is accepted, and an empty shortlist answers null
without a call. `code` is a string, so it carries a type code or a position id. Rendering,
candidate search and the confidence needed to write stay in the job: a wrong type is a
cheap edit, while a merge can't be undone until cadre has splits.

**Bulk inference, later**

Provider batches typically cost half but can take up to a day. pydantic_ai's
`BatchModelRequests` queues the requests of concurrent runs into shared batches, so it can
sit inside `Inference` without changing `Task`, `Question` or any job. What it would add:

- a bulk setting on `Inference`, for large runs. `train` and small `--limit` runs stay live;
- a much higher concurrency limit, as every queued question is a waiting run;
- a table of pending message histories, so a restarted run collects the batch it already
  paid for. The answer cache alone only covers finished ones;
- rejected answers (`check`) and expired requests going into a further batch.

The MVP builds none of this. It only keeps the plural interface and the staged pipeline
that make it possible.

One limit to accept: questions in one call can't depend on each other's answers. Offices
created during placement are not candidates for later groups in the same run, so the job
reconciles the leftover groups among themselves before it creates anything.

**Not in the shared layer yet**

- `gold.py` (verdicts, recall and accuracy) already works on codes and candidates, apart
  from its `PositionContext`. Move it to pepkit with `body_alignment`, its second user.
- The same goes for the names-and-territory context in `context.py`, which
  `position_dedupe` or `body_alignment` will want.
- An analyst-then-reviewer step, as kombinat's xref has, is two `ask_all` stages in a job.
- A spending cap across a run: it fits behind `Inference` without changing callers.

## What goes where

**pepkit** (shared)

- **Built:** `pepkit/pepkit/llm.py`: `Inference`, `pick_all` and their types, as above.
  Token usage is stored with each answer.
- **Built:** `pepkit/pepkit/wikipedia.py`: article fetch and HTML reduction. Articles are
  cached for 30 to 60 days and requested with `FTM_USER_AGENT`.
- **Built:** `pepkit/pepkit/requests.py`: `fetch` reads non-JSON responses, and all
  Wikimedia wikis share one request budget.
- Still to add to `wikipedia.py`: PetScan and list links, ported from peploop's
  `wikipedia.py`, with a cache table. PetScan reports errors inside HTTP 200.
- `pepkit/pepkit/cadre/facts.py`: let `FactBuilder` take a source URL and not only a
  Wikidata `Item`.

**Job** (`jobs/jobs/wikipedia_extract/`): `__main__.py`, `country.py` (YAML model),
`extract.py` and `extract.md`, `offices.py` and `offices.md`, `verify.py` and `verify.md`,
`publish.py`, `data/countries/mt.yml`, `README.md`.

**Reused as is:** `WikidataClient`, `parallel_map`, `connect`, `write_record`, cadet's
reconcile methods. `Decision` and its candidate validator move from
`position_alignment/decide.py` into pepkit as `Choice` and `pick_all`.

**Not ported from peploop:** QuickStatements, the send ledger, `mint`, the position
index, `policy.py` as a whole, message batches. Of its roughly 30 policy rules, start with
the scope, future-date, ended-too-long-ago and quote checks. Add others when Malta shows
the error.

## Steps

1. **Built: `pepkit.llm`**, with `position_alignment` moved onto `pick_all` in the same change. Its
   prompt, modes and decision rules stay the same, but its loops now build all contexts
   first, then pick, then write. `train` keeps its printed order by collecting results.
   `eval` replays become free when nothing changed. This is useful on its own and can land
   before the rest.
2. **Built: article fetching** in `pepkit.wikipedia`, with the cache and pacing changes.
3. **Country file and seed**: PetScan and list links in `pepkit.wikipedia`, then port Malta's `seeds` and `census` from peploop.
4. **Extract and quote gate**, on 20 people, read by hand.
5. **Office placement**, dry run over all of Malta.
6. **Verify and publish**, dry run, then `--write` to the test server.

Command: `python -m jobs.wikipedia_extract mt [--limit N] [--write] [--output DIR]`.
`--limit 0` stops after seeding, to tune categories without paying for inference.

Reports: `seeds.csv` (people per entry, and how many only that entry found),
`people.csv`, `offices.csv` (placed, created, expected but unattested), `tenures.csv`
(every tenure with quote, decision and reason).

## Verification

- `make check` in `pepkit/` and `jobs/`. Tests use pydantic_ai's `FunctionModel` and a
  mock transport, as `test_position_alignment.py` does. Rules to cover: unknown YAML keys
  are refused, an unquoted value is dropped, any change to a task or prompt misses the
  cache, a cached answer that fails `check` is asked again, `pick_all` refuses a code that
  isn't listed, one failed question leaves the others answered, and each
  tenure-matching case above.
- `position_alignment eval` gives comparable results before and after the move to
  `pick_all`, and a second run makes no model calls.
- A second identical run makes no model calls and changes nothing in cadre.
- By hand on Malta: 50 random tenures from `tenures.csv` against their articles, and every
  created office checked for an existing twin. Report precision and total token use.
- Compare the current House and cabinet with Wikipedia's lists, for recall.
- Then draft `si.yml` without changing the format. If Slovenia needs a new key, the
  format is not finished.

## Open

- What precision is good enough to write to production?
- Audit notes would hold quotes about people. cadre has not decided how removal scrubs
  events (`api/docs/removal.md`), and this adds to that question.
- Should an expected office that no article attests still be created, so gaps show in
  cadre and not only in the report?
