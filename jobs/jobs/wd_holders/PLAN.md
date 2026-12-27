---
description: A per-country job that brings the Wikidata holders of PEP positions into cadre, as persons and tenures.
date: 2026-12-27
tags: [wikidata, persons, tenures, positions, P39, P1308, jobs, pepkit]
---

# wd_holders

Delete this file once the job's README covers what is built.

## Context

`wd_positions` brings a country's offices into cadre and `position_alignment` types them.
Nothing yet brings in the people: `wd_person` imports one person at a time. This job starts
from the positions cadre holds and imports everyone Wikidata says held them.

```
wd_positions de -> position_alignment -> wd_holders de
```

## Decided

- **Positions:** those with a type and a `wikidata` record whose `in_scope` is true in
  cadre's position exposure. The job holds no list of types. Untyped and `unclassified`
  positions are left out, although cadre counts them as in scope; the run logs how many.
- **Holders:** skip people dead for over 5 years, or born over 120 years ago with no death
  date, since cadre would strip their details at the next sweep. The living stay, however
  old their term.
- **Doubles:** people are matched by QID only. Anything beyond that is out of scope.
- **Undated statements** are imported, although cadre treats their holders as in office
  today. The run logs how many it wrote without any date, own or from a term.
- **Offices:** only the positions selected. A holder's other offices are left to runs for
  those positions, or to `wd_person`.

## Measured (2026-12-27)

| | Malta | Lithuania |
|---|---|---|
| Positions with a QID | 86 | 271 |
| P39 holders | 342 | 1,474 |
| P39 statements | 534 | 2,699 |
| of these, without start or end | 117 | 138 |
| Holders who died before 2021 | 95 | 212 |
| P1308 holder/office pairs | 28 | 365 |
| of these, not stated by P39 | 14 | 21 |
| Holders in cadre by QID | 82 | 151 |

These cover all positions with a QID, before the type filter. Positions and people in cadre
are from the local copy.

- **Alignment comes first.** The local copy has 1 typed position among 115,992 with a QID, the
  test server 33. Until a country is aligned, this job finds nothing for it.
- **P1308 mostly repeats P39**, so writing both would create doubles wherever dates are missing.
- QLever allows 600 s of query time an hour. Use WDQS (`session.service`), which answered
  these lookups by QID.

## Pipeline

1. **Select positions.** `areas_for(country_root(cc), api.territories)` gives the country and
   its subdivisions. Read `all_positions(aligned=True)`, filter by territory and QID here (a
   country can have too many territories for a query string), then read `position_exposure`
   through `parallel_map`. Drop `generic_positions()`.
2. **Index QIDs.** Map every `wikidata` record of a position, and the canonical QID of a
   redirect, to its cadre id. A QID that leads to two positions is reported and skipped.
3. **Find holders.** P39 by `holders_for`, 40 positions a query; P1308 from the position items.
4. **Read holders in chunks** of about 200, so a large country neither fills memory nor loses
   its work when interrupted. Statements are read from the item, not from SPARQL.
5. **Filter.** Humans only, then the cutoff. Skip deprecated statements and those without a
   valid ID.
6. **Plan and write** each person, then their tenures. A person with no usable statement is
   not created.

## Writing to cadre

- **Person:** `wikidata/<QID>`, with `same_as` for a redirect. Facts come from `person_facts`
  and keep its origin, so this job and `wd_person` refresh one contribution instead of
  competing. Existing people get the same refresh; facts from other sources stay.
- **Tenure:** `wikidata-p39/<statement>` or `wikidata-p1308/<statement>`, facts from
  `tenure_facts`. cadre folds matching terms; the job never asks for a merge.
- **Legislative terms:** where a statement names one parliamentary term (P2937), the dates
  stated on that term become `periodStart` and `periodEnd`, beside any dates of the
  statement. A statement that names several terms, or whose dates lie outside its term, gets none.
- **P1308 only fills gaps:** it is used when the holder has no P39 for that position. In the
  Malta pilot it added nobody.
- **Acting and interim holders** are imported with their `role`, as they exercise the function.
- **Elections and cabinets:** a statement also gets the `electionDate` of the election it names (the last round),
  and the dates of its cabinet if it names no term.
- **Never reassign:** a known tenure key that joins another person or position is reported
  and left alone.
- **Vanished statements** are left alone. Reporting them comes after the MVP.
- **Refusals:** a suppressed person takes no facts. Report that and continue the run.
- **Positions and bodies are never written.** Refreshing them is `wd_positions`' work.

## Command and report

```sh
python -m jobs.wd_holders mt --output /tmp/holders-mt.csv
python -m jobs.wd_holders mt --write --output /tmp/holders-mt.csv
```

Flags as in `wd_positions`: `--write`, `--output`, `--limit` (positions), `--refresh`. No
model and no `ANTHROPIC_API_KEY`. Unlike `wd_positions`, a run does not skip what cadre already
holds: new holders appear on known positions.

One row per statement: see the README. `--limit` counts positions.

## Changes in pepkit

Built:

- `read_holders` in `wikidata/tenures.py` reads the statements of many offices and people at
  once. It returns both P39 and P1308; the job applies the rule that P1308 only fills gaps.
- `prepare_person` and `prepare_tenure` in `cadre/publish.py` plan a holder and a term without
  a `Publisher` or `Body`.
- `tenure_facts` in `cadre/terms.py` adds terms, cabinets, elections and roles, so `wd_person` and
  the leadership jobs get them too. Fetch the items of the `LINKED` qualifiers for it.

Reused as is: `session`, `areas_for`, `country_root`, `person_facts`, `Write.send`,
`tenure_facts`, `same_ends`, `vanished`, `parallel_map`.

The job itself is `__init__.py`, `__main__.py` and `README.md` in `jobs/jobs/wd_holders/`, with
tests in `jobs/tests/test_wd_holders.py`.

## Steps

1. Built: the pepkit changes and the job, with tests.
2. Done on the test server: Malta's 78 positions imported, 50 of them typed and in scope, then
   160 people and 292 terms, 27 without a date. A second run created nothing, and 50 random
   terms agreed with Wikidata.
3. Next: a larger country, to measure run time. The test server limits the request rate.

## Verification

- `make check` in `pepkit/` and `jobs/`.
- Tests, one per rule: untyped and out-of-scope positions are not selected; the cutoff at its
  boundaries; P1308 only fills gaps; a reassignment is refused; a person with no usable
  statement is not created; a dry run writes nothing.
- A second `--write` run on Malta creates nothing and leaves the tenure count unchanged.
- By hand: 50 random tenures against Wikidata.

## Open

- **Dating the undated.** How to find the missing dates later, for example with a research job
  that takes cadre's tenures without any date as its queue. Terms date 53 of Malta's 117
  undated statements and about 328 of Estonia's 896, but only 6 of Ireland's 859. The rest
  carry almost no other dated qualifier.
- **One statement for many terms.** Wikidata often states a whole career in parliament once,
  where mySociety has a tenure per term. After their MP positions were merged, 31 of Malta's
  MPs have tenures from both, and only one pair folded. cadre's rule is right not to fold
  them; whether the long one becomes a parent of the others is open in its tenure design.
- **Positions for one term.** "Member of the 13th House" is a position of its own on Wikidata,
  beside "Member of the House". 18 of Malta's 130 MPs hold both.
- **EU and international offices** are reached by no country run.
- **Exposure reads.** One request per typed position may be slow for France (72,697 positions
  with a QID). If so, cadre's position list should gain an `in_scope` filter, rather than the
  job working out rules itself.
- **The cutoff** repeats two constants of cadre's removal rules (5 and 120 years). Should cadre
  publish them?
- **Dissolved territories.** `areas_for` keeps active ones only, so offices of abolished
  districts are left out.
