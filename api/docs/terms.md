---
description: Terms — how a body's legislative calendar dates open tenures for exposure and retention.
date: 2026-12-15
tags: [terms, body, tenures, exposure]
---

# Terms

The mySociety data identifies the members of the 19th Bundestag but leaves
the term open. The [Bundestag's calendar](https://www.bundestag.de/resource/blob/189722/Bestaendeuebersicht.pdf#page=11)
gives its end as 26 October 2021. Recording that date once on the body lets
cadre use it for all those tenures.

## Rules

Calendar

- A term belongs to one body. Both dates are required, each to year, month
  or day precision. A label and a source URL are optional.
- Terms are immutable. A data editor corrects a term by deleting it and
  adding its replacement. Both changes appear in the body's history.
- Terms can overlap. A body can have only one start in a month, even on an
  identical submission. A year-only start reserves the whole year.
- Terms go with their body on deletion or merge. Identical terms collapse
  on merge. Conflicting calendars prevent the merge.

Tenures

- A position whose type names the body type `legislature` uses its own body's
  calendar. Cadre matches `periodStart`, or `startDate` when absent, to the
  term's start. Both must give the same year and month. There is no stored link.
- When neither `endDate` nor `periodEnd` is known, the calendar end can supply
  `ended_on` for exposure and retention. A later declaration takes precedence.
  The usual death, dissolution and future date rules apply (`tenures.md`).
- The inference leaves tenure status, facts and folding unchanged. Only a
  `periodEnd` fact supplies `term_end`. Tenure writes and repicks use the
  current calendar. `cadre reprocess` catches up the remaining tenures.

## Open

- How do we handle a chamber where only some seats come up for election
  each time?
- How do we spot gaps in coverage of the next term before a whole cohort
  falls out of the export?
- For an individual appointment such as the World Bank presidency, what use
  can we make of the expected duration when the actual end is unknown?
