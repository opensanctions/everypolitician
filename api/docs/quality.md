---
description: Quality — data imperfection as the starting point, the principles for coverage, correctness, currency and attribution, which mechanisms serve each, and the questions still open.
date: 2026-12-27
tags: [quality, coverage, correctness, currency, attribution, imperfection, gaps]
---

# Quality

Sources of office-holding are broken and divergent, and cadre is built to hold them as
they are. Most of its mechanisms exist to deal with information that disagrees, lacks
dates or stops halfway. That the data is consistent across the world is a three-year
ambition, not the starting point. This document says what the ambition is, which
principles steer the work towards it, and what each mechanism is there for.

The principles serve internal steering and as soft checks on the code base: are we
going the right way. They gate no export and promise nothing to a customer.

## Principles

The ambition

- Consistency means four things: the same offices in every territory, the same
  modelling of the same kind of office everywhere, no contradictions between sources,
  and coverage that complies with the AMLR globally.

Coverage

- An office that a regime expects is covered when its current holder is known.
- Coverage is measured against expected positions: the offices the rules say should
  exist in a territory.

Correctness

- Diverging values are kept side by side rather than one of them picked as true.
- A double is kept rather than a merge made on a doubtful match.
- Correctness is checked on samples a person has reviewed.

Currency

- Whether someone holds an office today depends on the office.

Attribution

- Every fact is traceable to a source.

Imperfections cadre lives with

- Sources that diverge on a fact.
- Dates that are missing.
- Depth that is uneven between territories.
- A data model simplified to keep the effort realistic.

Checks

- Each job reports what it could not resolve.
- A person reviews samples, which is how correctness is checked.
- This document says in prose what good looks like. It states principles and holds no
  numbers, current or historical: a tally is out of date the day it is written.
- What stays unresolved is accepted in a gap statement, published per territory.

## What cadre has for it

| For | Mechanism | Where |
|---|---|---|
| Coverage | Regimes and their rules, which say what is expected; position types and the alignment of positions to them; the territory tree | `exposure.md`, `model.md` |
| Correctness, diverging values | A fact per record and author, so two claims stand as two rows; `deprecated` for a value known to be false; picking, which fills the columns logic reads without discarding a claim | `facts.md` |
| Correctness, doubles | Records as the unit that merges and splits move; reconcile, which proposes candidates and never decides; the strict rule under which tenures fold on their own | `identity.md`, `reconcile.md`, `tenures.md` |
| Currency | A tenure's picked status and the date it counts as over from; death and dissolution; a body's legislative calendar; the sweep that applies what the clock alone changes; exposure that uses a tenure without dates | `tenures.md`, `terms.md`, `logic.md`, `exposure.md` |
| Attribution | Source URL, origin and author on every fact; the audit event of the write and its note; `sourceUrl` in the export | `facts.md`, `audit_log.md`, `export.md` |

## Open

Currency

- What "depends on the office" comes to for an elected office and for an appointed one.

Correctness

- A gap is not in general better than a wrong value: that runs the risk of never
  stating anything. A diplomat's accreditation is left empty rather than guessed
  (`diplo.md`). Where else caution wins, and where stating something does.

Attribution

- The admin "New" dialog writes a name without a source (`ui.md`).

Checks

- What a job's report holds, and where it goes.
- What a territory's gap statement is drawn from.

Model

- Which simplifications of the model are deliberate, by name.
