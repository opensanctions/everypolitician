# Pages about a country's positions

Run from `jobs/` with the cadre environment described under
[publishing to cadre](../../../pepkit/README.md#publishing-to-cadre). It needs no model.

```sh
python -m jobs.wd_pages at --lang de,en --output /tmp/pages-at.csv
python -m jobs.wd_pages at --lang de,en --write --output /tmp/pages-at.csv
```

The job proposes web pages that may describe a position and list its holders, as
candidates in cadre's queue of position pages. It covers the positions `wd_holders` does:
those with a QID and a type that cadre finds in scope of a PEP rule. `--limit` reads only
some of them, and `--refresh` refetches Wikidata.

A page is found in one of these ways, which the `method` names:

* `wikidata P856`, `wikidata P973`: the office's item gives it as its website, or as a
  page that describes it.
* `wikidata reference`: a statement of the office's item cites it.
* `wikidata P39 references`: at least two people cite it for holding the office.
  `holders` counts them. A page that one person cites is mostly about that person.
* `wikipedia <lang>`: the office's article in that edition lists it among its external
  links. What the article cites for single claims is not taken.
  `--lang` names the editions to read, English by default.

A page found in several ways is proposed once, under the first of them. Wikimedia's own
pages are never proposed, nor are web archives and searches.

Runs can be repeated. A page the position already has is `known` and left as it is,
whatever its `page_status`, so one that was rejected is not proposed again. The rest are
`add`, which a dry run only reports.
