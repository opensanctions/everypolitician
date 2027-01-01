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

With `--batch`, the extraction hands its questions to the provider's batch API, at half
the price, and ends. The same command run later collects the answers, usually within an
hour and at most after a day. Until then `waiting.txt` lists the people without an answer,
the reports lack them, and `place` and `publish` refuse to run. A country's trial runs are
better without it.

`--limit` takes people from each sweep entry in turn. Offices are collected
for the last 50 years, or from the year the country file gives as `since`. People who by
Wikidata died before then, or were born over 90 years earlier, are left out. So are those
whose articles show as much, marked `out of scope` in `facts.csv`. A tenure that ended
before then is marked `ended too long ago`.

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
* `none`: not a body, such as a one-off commission or a ministry that cadre doesn't
  have. Its offices stand without a body.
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
* A tenure that began over 7 years ago and has no end is left out, as cadre would take it
  to go on. That holds even if the articles call it current, since many are out of date.
  Membership of a ruling family and senior roles in it are for life, so they are kept unless
  the articles say they ended, and so is the reign of a monarch with such a role.

Runs can be repeated. A tenure that vanishes from an article is left alone.

`citizenship` and `country` are different claims. `citizenship` needs an article to say
that the person is a citizen or national. "A Maltese politician", or an office in Malta,
only makes a `country`. Most articles never state a citizenship.

## Country files

`data/countries/<code>.yml` says where to look for a country's office holders. To add or
change one, follow [the rules for country files](data/countries/README.md).

An entry's `hint` only shows up in the reports. The model that reads the articles is not
shown it, as it would suggest answers. `notes` are part of its prompt, so changing them
asks about everyone again.
