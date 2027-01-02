---
description: Tenures — one per term, identified by their ends and dates rather than by text, folded at write time and in reprocess under a strict rule, with date columns and the end they count from picked from facts.
date: 2027-01-02
tags: [tenures, identity, merging, facts, succession, occupancy]
---

# Tenures

A tenure is one person holding one position for one term, the Occupancy of the export.
It is a resource of its own with records per source, and the resource where duplicates
pile up: the same term arrives from Wikidata, a parliament crawler and EveryPolitician,
each under a key of its own that no other job can know. A tenure cannot be folded by
`same_as` the way a person with a QID is, so its identity is decided here, by structure.

## Rules

One per term

- A person who holds a position over several terms has one tenure per term, each with
  its own records.
- Wikidata relations beyond P39 become tenures too, for example SOE management.
- Tenures and position or body succession are rule-driven models. They need no lookups.
- Precisely dated tenures refine less precisely dated positions.

Ends

- A tenure names its person and position as records, resolved to resources on every
  read (`identity.md`). A merge that moves the records moves the tenure with no update.
- Each record of a tenure also keeps the ends its own writes named, and the tenure's are
  picked from them, the last written first. A fold puts several sources on one tenure,
  and only this tells whose is whose when their person or position is split: each side
  then gets its own records back, dates and all. A record that never said stays.

Identity

- Tenures are not reconciled by text and do not use the full-text index of
  `reconcile.md`. A candidate for a tenure is a live tenure whose person and position
  resolve to the same resources, compared on the resolved IDs and never on the stored
  keys.
- Two tenures of one pair are one term when no same-named date contradicts, and one of
  these holds:
  - Their starts fit and their ends fit, if only to the year: 2018 fits 2018-04-08, and
    a term start fits a start date in the same month. Of two terms that start in one
    year, the first also ends in it, so this can only join terms that are short or too
    vaguely dated to tell apart.
  - Their starts or their ends name the same month, and the other is missing on one side:
    nobody starts or leaves one job twice in a month.
- A start is the start date or the term start, an end the end date or the term end, and
  either agrees across sources. Only stated dates count. The declaration date and an
  inferred end take no part: a death ends all open tenures of a person on one day, and a
  calendar may be corrected after the fold. A tenure without dates is never anyone's
  term. Exposure does not depend on term fidelity, so a missed fold costs two
  Occupancies in the export and nothing else.
- The rule is not transitive, so a tenure matching two others that contradict each
  other is ambiguous. Only a match that is unambiguous from both sides folds; the rest
  waits for a human or a job.
- The strict rule governs automation only. An explicit merge, by `same_as` or the
  merge route, is refused only on a contradiction, so a person or a job may merge 2011
  against 2011-04-23 on their own judgement.
- The fold happens in the write. A tenure write with an unknown key creates the tenure
  and then folds it into its one match among the live tenures of the pair; a write to
  a known key never folds. This is the one place the application decides identity
  itself; the exception to "resolution is a job" holds because the rule is structural,
  not a judgement.
- Two tenures marked distinct are never folded (`identity.md`).
- A person or position merge brings the tenures of two sources onto one pair, and
  nothing re-examines them in the merge. `cadre reprocess` sweeps every pair with
  several live tenures and folds under the same rule.

Dates

- `startDate`, `endDate` and the term and declaration dates are Occupancy facts. The
  date columns are picked from them (`facts.md`).
- `status` is picked too, and dates never move it back to `unknown`: only an explicit
  write sets that. A past death of the holder ends the tenure whatever its dates say.
  Exposure uses tenures with or without dates (`exposure.md`).
- A tenure known to be over, nobody knows since when, has a `status` fact that says
  `ended`, with its source. It outranks the status that any write sends, so an import
  that still believes in the tenure does not reopen it, and it survives a merge. The
  dates outrank it. `ended` is the only value it takes: what is current changes with
  time, so that stays a plain column. Retiring the fact leaves the status as it is.
- A merge or fold keeps a known status over `unknown`, whichever tenure survives.
  Between two known ones the survivor's stays, and the dates then decide as above.
- `ended_on` is the date a tenure counts as over from, for its windows. A future date
  never reaches it. A declaration date or the body's legislative calendar
  (`terms.md`) may set it without ending the status.
- The dissolution of the tenure's position, or of the body that position sits in,
  works as the holder's death does: once the date has passed it cuts any later end
  in `ended_on` and ends the status. A body above the position's own reaches
  nothing below it; the data quality does not carry it.
- The dissolution of the position's own territory does the same: nobody is mayor of a
  town that was merged away. Its date is the latest a tenure there can have ended. A
  territory dissolved on an unknown date ends the status and leaves `ended_on` to the
  tenure's own dates. A territory above it reaches nothing below it.
- Time alone never revives an ended tenure.

Succession

- `position_successor` is a temporal statement: position A replaced position B at a
  point in time. That it also keeps the two from being merged is a consequence, not
  its meaning.

## Open

Overlap

- Can tenures overlap?

Folding

- Contradiction after the fold: an open tenure folds into a dated one on the start
  alone, and an end that arrives later on the open side is picked as the latest, so the
  contradiction is invisible. Whether picking should notice that a tenure's own records
  contradict, and what it does then.
- A source with one tenure spanning several terms, Wikidata's 2005 to 2021 against four
  per-term rows, stays a tenure of its own under the rule. Whether it becomes a parent
  of the terms, split by their boundaries, or is flagged as overlapping.

Dissolution

- A tenure ended by a dissolution whose fact is later retired is picked again, as
  after a retired death date: `ended_on` falls back to the tenure's own dates, and
  the status stays `ended` unless an end date still to come says `current`. Whether
  it should go back to the status it had before.
