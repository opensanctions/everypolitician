# wikipedia_extract

Reads the Wikipedia articles about a country's office holders and extracts their offices
and life facts, each with a quote, and works out which cadre territories and bodies the
offices belong to. It writes CSV reports and nothing to cadre yet.

```sh
python -m jobs.wikipedia_extract mt --output /tmp/mt              # only list people
python -m jobs.wikipedia_extract mt --output /tmp/mt --limit 20   # and read about 20
```

To read articles it needs `ANTHROPIC_API_KEY`, and `CADRE_API_URL` and `CADRE_API_TOKEN` to
look up territories and bodies. It takes `PEPKIT_DATABASE_URL` if the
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
* `bodies.csv` has a row per institution, with all the names it goes by. See below.
* `facts.csv` has names, gender, dates of birth and death, birthplace and countries.

A row with a `problem` failed a check in code, such as a quote that is not in the article
or a year that is not in the quote, and must not be used.

A tenure's `territory` is the place that entrusts the office: for an ambassador, the
sending state. Its `body` is an institution in its own right, such as a parliament, a
central bank or an intelligence service. Governments, ministries, local councils and
embassies are not given as bodies, since the title and territory already say as much.
An office in an institution of the European Union belongs to the Union; for a member of its
parliament, `constituency` is the country, if the articles name it.

## Bodies

`body` in `tenures.csv` is the name as printed. `institution` is what it stands for, once a
model has sorted all names of the country, and `body_status` what would become of it:

* `match`: it is the cadre body in `body_id`.
* `new`: cadre doesn't have it.
* `check`: a person has to decide, for the reason in the `note` of `bodies.csv`.
* `not permanent`: a one-off commission, an advisory board or a unit of something else. It
  gets no body, and its offices stand without one.

`territory_id` is empty where the place is unknown to cadre or the name could mean several.
International bodies go to cadre's `Global` territory.

The names of a country are sorted in a single question, so a new name asks it again and can
change how others are grouped. Read `bodies.csv` before using it.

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
