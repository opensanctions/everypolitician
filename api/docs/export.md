---
description: The export — one person-centric CSV stream of FollowTheMoney statements for zavod; what goes in it, how zavod comes to rely on cadre, and the questions still open.
date: 2026-12-30
tags: [export, statements, followthemoney, zavod, exposure, identity, facts]
---

# Export

The export is how cadre's data leaves it: zavod is to read it as the OpenSanctions
`everypolitician` dataset and publish the PEP data customers screen against. Facts are
statements at small scale (`facts.md`), so the export is a statement stream, and it
carries the PEP decisions as the properties and topics customers already filter on:
`role.pep`, `pepRegimeId`, `pepRuleId`.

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

- A person is exported while any window of theirs is exposed or former under some
  regime, and while they are neither restricted nor suppressed (`removal.md`).
  A system rule that removes a person closes their windows, so a dead holder
  stays in the export for as long as a window holds, and no longer than five
  years. This is computed for the day of the export, not read from the status
  the sweep last set.
- Every live tenure of an exported person is exported, whatever its own exposure.
- A position is exported when an exported occupancy names it, and only then.

IDs

- `entity_id` and `canonical_id` are always the cadre ID, `ep-<resource>-<id>`.
- Occupancy `holder` and `post` point at the cadre IDs of the person and position.
- The export never canonicalises on a QID: what a `wikidataId` identifies, and which
  entities merge over one, is zavod's decision.

Values

- Statements come from live facts: retired facts and the facts of tombstoned resources
  never go out.
- A value deprecated on a resource blocks every fact with the same property and value
  on that resource, from any record and any author, whatever its `lang`.
- No rank cut: every rank but `deprecated` goes out, `derived` included.
- `notes` are internal (`facts.md`) and never go out, nor do their source URLs.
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
- `wikidataId` goes out as a statement like any other fact.
- `sourceUrl` from each fact's `source_url`, on that fact's entity.
- `name` from the picked label, when no name fact carries that value.

## zavod

zavod is to take position classification and exposure from cadre rather than decide them
itself. Today it holds a `position` table: crawlers call `categorise()` at crawl time
and drop a position unless it is marked as PEP, the Wikidata shed and the
`ann_pep_positions` analyzer read the same table, and humans edit the PEP flag and the
scope and role topics on the positions page of the zavod UI.

- Position classification becomes position alignment. Each position is aligned to a
  position type, and the PEP flag and topics zavod stores today are derived from it
  (`exposure.md`). zavod's stored position decisions are not imported.
- The stored decision vocabulary stays the FollowTheMoney topics customers filter on,
  which the export derives from position types.
- Crawlers reach cadre through a framework that combines cadet with zavod's position
  helpers (`zavod/stateful/positions.py`) and retires them.
- zavod's positions page, then its `position` table, retire once the Wikidata shed and
  the analyzer read from cadre's output.

## Open

zavod

- Whether zavod reads classifications from a snapshot synced at a cadence, or looks them
  up live.
- How positions a crawler sees for the first time reach cadre: written by the crawler
  through the framework, or pulled from zavod by a job.
- Whether positions are seeded from zavod's table at all.
- The framework's shape: what it keeps from cadet and from the position helpers, and
  where it lives.
