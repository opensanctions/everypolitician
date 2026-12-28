# wikipedia_extract

Reads the Wikipedia articles about a country's office holders and extracts their offices
and life facts, each with a quote. A second run works out which cadre territories, bodies
and positions the offices belong to. A third checks the tenures once more and writes them.
All write CSV reports, and only touch cadre with `--write`.

```sh
python -m jobs.wikipedia_extract mt --output /tmp/mt              # only list people
python -m jobs.wikipedia_extract mt --output /tmp/mt --limit 20   # and read about 20
python -m jobs.wikipedia_extract.place mt --input /tmp/mt         # find them in cadre
python -m jobs.wikipedia_extract.publish mt --input /tmp/mt       # people and tenures
```

All need `ANTHROPIC_API_KEY`, and the last two need `CADRE_API_URL` and `CADRE_API_TOKEN` with
a role that can read. They take `PEPKIT_DATABASE_URL` if the
[cache](../../../pepkit/README.md) is shared. It sends the user agent in
`FTM_USER_AGENT`. Articles and answers are cached: a repeated run asks only about people
whose articles, notes, prompt or model changed.

`--limit` takes people from each sweep entry in turn. Offices are collected
for the last 50 years. People who by Wikidata died before then, or were born over 140
years ago, are left out. So are those whose articles show as much, marked `out of scope`
in `facts.csv`. A tenure that ended before then is marked `ended too long ago`.

* `seeds.csv` has a row per sweep entry. `only_here` counts the people no other entry
  leads to.
* `people.csv` has a row per person found, by Wikidata item, or by wiki and page id for
  an article without an item. Those may not be about people.
* `tenures.csv` has a row per period in an office, in the article's words. Two articles
  that word an office differently can yield it twice.
* `facts.csv` has names, gender, dates of birth and death, birthplace and countries.

A row with a `problem` failed a check in code, such as a quote that is not in the article
or a year that is not in the quote, and must not be used.

A tenure's `territory` is the place that entrusts the office: for an ambassador, the
sending state. Its `body` is an institution in its own right, such as a parliament, a
central bank or an intelligence service. Governments, ministries, local councils and
embassies are not given as bodies, since the title and territory already say as much.
An office in an institution of the European Union belongs to the Union; for a member of its
parliament, `constituency` is the country, if the articles name it.

## Placing in cadre

`place` reads `tenures.csv` and has [`pepkit.resolve`](../../../pepkit/README.md#matching-and-typing)
find each body and position in cadre, or plan to add it. `--write` adds them. It writes no
tenures. Three reports go next to its input: `bodies.csv` and `positions.csv`, with a row for
each thing the names were sorted into, and `placed.csv`, with a row per tenure and the ids it
would be written under. The `status` is one of:

* `found`: it is the one in cadre with that `id`.
* `new`: cadre has nothing that is certainly the same. `likely` names possible doubles.
* `none`: not a body, such as a one-off commission, an advisory board or a ministry that
  cadre doesn't have. Its offices stand without a body.
* `open`: no certain territory, or no answer from the model. Nothing is written.

A ministry is never made up from an article, but one that `wd_positions` brought to cadre is
found. A new thing only gets a type of `high` confidence. The rest is for
`position_alignment`.

## Publishing

`publish` reads `placed.csv` and `facts.csv`, so `place --write` has to come first: only
tenures whose position is in cadre can be written. A second, stronger model judges each one
against the articles, and what it doesn't find supported is left out. `published.csv` has a
row per tenure with the `decision` and `reason`.

* People are recognised by their Wikidata item, and those without one are left out, as are
  those who died over 5 years ago or were born over 120 years ago. Their biography comes
  from the item, and the articles add what it lacks.
* A tenure that agrees with one in cadre on the year of its start or end, and contradicts
  neither, adds its evidence to that one. One that overlaps a tenure with other dates, or
  agrees with several, is only reported.
* Without dates, a tenure is written only if the articles call it current and cadre has no
  other for the same person and position.

Runs can be repeated. A tenure that vanishes from an article is left alone.

`citizenship` and `country` are different claims. `citizenship` needs an article to say
that the person is a citizen or national. "A Maltese politician", or an office in Malta,
only makes a `country`. Most articles never state a citizenship.

## Country files

`data/countries/<code>.yml` is written by hand, named by rigour territory code. It holds
what neither cadre nor the code can know; `country.py` documents every key and refuses
unknown ones.

* `sweep`: the categories, and articles that link to office holders, to look in. Prefer
  several narrow categories to one deep one. A `hint` says in words what being listed
  there suggests. It is a lead to check, never evidence.
* `ignore`: titles that are never an office, and people to leave out with the reason.
* `notes`: how offices here differ from what a reader would expect.

Positions are not listed here: cadre holds them, and missing ones are created there.

Hints only show up in the reports: the model that reads the articles is not shown them,
as they would suggest answers. `notes` are part of its prompt, so changing them asks about
everyone again. The first of the `languages` is the default `lang` of a sweep entry.

To add a country, write its `sweep`, run it, and adjust depths and `exclude` by
`seeds.csv` until the entries bring in few people who held no office.
