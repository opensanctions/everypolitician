---
description: The domain model, resource by resource — the decisions behind each resource; the tables in cadre/model/ hold the columns.
date: 2026-12-30
tags: [model, schema, territory, regime, rule, position, body, person, tenure, fact, reconcile]
---

# Model

Resources are named in the singular. Columns hold what logic queries on; facts hold
descriptive and multi-valued data such as names in other languages and source URLs;
records hold external identifiers. Resource IDs are serial per table; the API uses the
integer, the export mints `ep-<resource>-<serial>`. The columns themselves, with their
constraints and the comments that explain them, are the tables in `cadre/model/`; this
document says which decisions shaped each resource; the README introduces them.

## Reference data

- **territory**: always includes all rigour rows, expanded with finer units from
  GeoNames, Wikidata and other sources. Only rigour rows have a `code`. Status
  `dissolved` means the territory no longer exists but its holders can still matter; it
  can have a dissolution date, and either ends the tenures there (`tenures.md`);
  `historical` means it ceased before the data's temporal scope and is set by hand.
- **regime**: issued by a territory. Its **rules** each cover position types at
  territory levels, with a minimum population, a scope relative to the issuer, and the
  periods after office the regime demands and allows. The links from a rule to its
  position types are written with the rule.
- **body_type** and **position_type**: what bodies and positions are aligned to, and
  what rules name. Their topics are the FollowTheMoney topics the export derives for
  what is aligned; their examples are names of instances.

- **world**: one row holding the world version, which every write to a territory,
  regime, rule, body type or position type moves on. Computation over the policy side
  is cached by it (`logic.md`).

The candidate types are in `data/types.yml`, the regimes and rules in `data/regimes/`.

## Instances

- **body**: state or not. Its territory is the jurisdiction, a party's or a church's
  subnational organisation being a body of its own in its territory; its parent is the
  body it is part of, a committee's legislature. A diplomatic mission also has a
  receiving territory (`diplo.md`). Its dissolution date is picked from its
  `dissolutionDate` facts. Once the date has passed the body is `dissolved`; a date
  still to come changes nothing until `cadre reprocess` finds the day arrived.
  `historical` outranks `dissolved`, and retiring the fact returns the status to
  `active`. The date also ends the tenures of the body's own positions (`tenures.md`).
- **term**: one legislative period on a body's calendar. Its dates can bound
  open tenures for exposure (`terms.md`).
- **position**: its territory is the one that entrusts the function, always set and
  independent of the body's, since most positions have no body; a write that gives
  none takes the body's. A diplomat's is the sending state, beside a receiving
  territory (`diplo.md`). Its FtM
  `country` and `subnationalArea` are derived from it (`facts.md`). A position whose territory, or any territory above it, is
  `historical` is historical whatever the write says. Otherwise its status follows
  its own picked dissolution date as a body's does, and is as written when it has
  none; the date ends its tenures. Its type is null until aligned.
- **position_successor**: position A replaced position B at a point in time, a
  temporal statement. A table rather than a column, so splits and joins can be
  modelled; as a consequence the two are distinct positions and never merged.
- **position_page**: a URL that may describe a position, its holders included, used by
  an agentic workflow to extract them. An internal artefact of the position, deleted
  with it.
- **person**: a label, the birth and death dates picked from its facts, and a
  tombstone; everything else is facts.
- **tenure**: the Occupancy of the export (`tenures.md`).

## Cross-cutting

- **record**: one external identifier of one resource, and the handle merges and splits
  move (`identity.md`).
- **distinction**: two resources decided not to be one, by a split or directly (`identity.md`).
- **fact**: a key-value statement about a resource, attached to one of its records
  (`facts.md`).
- **reconcile**: one derived row per live resource, never written by a job
  (`reconcile.md`).
- **account**: a user or a job, the author of every fact (`security.md`).
- **audit_event** and **audit_resource**: one row per write call, and one per resource
  it touched (`audit_log.md`).

## Open

- Can a position link to more than one body?
- `historical` marks what ceased before the data's temporal scope. Where that scope
  starts.
- A status of `dissolved` written with no dissolution date stands as written, and
  only a status the date set returns to `active` when the date goes. Whether the
  status should follow the date alone.
