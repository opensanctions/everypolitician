---
description: The export — one person-centric CSV stream of FollowTheMoney statements that zavod reads; what goes in it, and the questions still open.
date: 2026-12-13
tags: [export, statements, followthemoney, zavod, exposure, identity, facts]
---

# Export

The export is how cadre's data leaves it: zavod reads it as the OpenSanctions
`everypolitician` dataset and publishes the PEP data customers screen against. Facts are statements at small scale (`facts.md`), so the
export is a statement stream, and it carries the PEP decisions as the properties and
topics customers already filter on: `role.pep`, `pepRegimeId`, `pepRuleId`.

## Rules

Shape

- One stream of FollowTheMoney statements in CSV, the statement CSV columns of
  followthemoney, every statement in dataset `everypolitician`.
- A CLI command, `cadre export`, writes it for the day it runs, to a path or to stdout.
  Moving the file to where zavod reads it is a scheduler's job.
- Three schemata: Person, Occupancy, Position. Bodies, territories, regimes and rules
  are not entities in the stream; regimes and rules reach consumers through their codes.
- The stream is person-centric: it walks the exported persons and emits each one's
  occupancies and the positions they name. A position held by several people may be
  emitted more than once, which the statement model tolerates.
- zavod reads the whole dataset on every run, so the stream is neither ordered nor
  built to be diffed.

Selection

- A person is exported while they are exposed or retained under some regime, while
  their data is retained, and while they are neither restricted nor suppressed
  (`removal.md`). Both exposure tests are needed: a rule with no `after_office_maximum`
  retains its window forever, while retention counts named periods only, so a
  lapsed person can still hold a retained window. Retention is computed for the day
  of the export, not read from the status the sweep last set.
- Every live tenure of an exported person is exported, whatever its own exposure.
- A position is exported when an exported occupancy names it, and only then.

IDs

- `entity_id` is always the cadre ID, `ep-<resource>-<id>`. `canonical_id` is the QID
  of a person or position with exactly one live `wikidataId` fact, else the cadre ID.
  An occupancy never takes a QID.
- A QID is one person: resources sharing it merge in zavod, and their cadre IDs
  become its referents.
- Occupancy `holder` and `post` point at the canonical IDs of the person and position.

Values

- Statements come from live facts: retired facts and the facts of tombstoned resources
  never go out.
- A value deprecated on a resource blocks every fact with the same property and value
  on that resource, from any record and any author, whatever its `lang`.
- No rank cut: every rank but `deprecated` goes out, `derived` included.
- A date contained in a more precise value of the same property is dropped, 1980
  beside 1980-05-01; a value that disagrees stays.

Generated statements

- Occupancy `holder` and `post`, and Occupancy `status` from the tenure's picked status.
- Topic `role.pep` on every exported person. `role.pep.frmr` is not used.
- Position topics from its type, its body type and its territory's level, as
  `exposure.md` defines them.
- `pepRegimeId` on the Person: the code of every regime under which they have an
  exposed or former window. `pepRuleId` on the Occupancy: every rule with a window
  that has not lapsed; on the Position: every rule that applies to it.
- Position `country` and `subnationalArea` from its territory, `subnationalArea` only
  where it is finer than the country. These are the derived facts already held
  (`facts.md`).
- `wikidataId` goes out as a statement as well as setting the canonical ID.
- `sourceUrl` from each fact's `source_url`, on that fact's entity.
- `name` from the picked label, when no name fact carries that value.

