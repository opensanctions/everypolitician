---
description: Identity of resources — records as the handle for external IDs and for merging and splitting, writes by key.
date: 2026-12-31
tags: [identity, records, merging, deduplication, identifiers, wikidata, zavod, export]
---

# Identity

Each row in a resource table describes one logical thing: one person, one position, one
body, one territory, one tenure. That is post-merge. Below it sits a record layer: the
many IDs jobs bring with them, each belonging to one resource, which is what merges and
splits move.

## Prior art

In FollowTheMoney and zavod, nothing is merged until export: a resolver groups
source entity IDs under a canonical ID, so merges and unmerges cost nothing. That does not carry over to resource tables, where
a person row must already be the merged person. The record below is the FtM entity ID
made explicit: the unit that survives merges and can be moved out again.

## Records

- A record is one (namespace, key) pair of one resource type: `wikidata/Q7747` on a
  person, `geonames/2950159` on a territory, a crawler's dataset and its entity ID. It is
  unique per (resource type, namespace, key), so one external ID is on at most one live
  resource. A resource holds many records; one job can hold several on one resource (the
  copy of a parliamentarian from the page about one term).
- Namespaces are many and ad hoc, not a controlled list; the API validates their format
  only: a namespace is a slug, a key passes FollowTheMoney's entity ID check. Two are
  special and validate their keys: `ep`, whose keys are the application's own IDs, for
  writes without an external key, including UI edits; and `wikidata`, whose keys must
  be QIDs. Every resource gets its `ep` record when it is created, so the application's
  IDs are looked up and written to like any other key; an unknown `ep` key never
  creates.
- Any account can write to any namespace. Who said what is the account on the fact.
- Facts join on (resource type, namespace, key), not on the resource row.
- Lookup by external ID is a record lookup: "the person for Q7747".
- A re-keyed crawler, or a QID that Wikidata merged away, is a new record beside a stale
  one; its `updated_at` shows the staleness. The API holds no Wikidata logic: sending the new
  key and deprecating the old is the job's business. QIDs are a namespace like any other
  and never become a resource's ID.

## Writing by key

Writes address record keys, never the application's IDs: `PATCH
/api/1/persons/r/wikidata/Q7747`. The write follows the record to whatever resource
holds it now. A key with no record creates a resource and the record. With `same_as`,
the new record is attached to the resource that holds the named records instead, and
records that sit on several resources merge them first. Attach is a merge judgement.

Creating without a key

- A user may create a person, position, body, territory or tenure whose only record
  is its `ep` record. Such a create takes what a create by key takes, but no
  `same_as`, which would merge rather than create.
- Only user accounts create without a key; a job is refused whatever its roles. A job
  always creates by key, since only a key makes a re-run update what the first run
  wrote instead of adding a duplicate. This is the one rule that reads an account's
  kind rather than its roles, because a role cannot say it: a job given an editor's
  role would otherwise get these routes too.
- A resource created without a key is known by its `ep` ID alone until a job attaches
  a record to it or merges it.

## Merge and split

- Never across resource types. People, positions, bodies, territories and tenures merge.
  The API only writes non-rigour territories, so a rigour territory is never merged away.
- Merge is a job action as much as a human one. The application does not build an entity
  resolution pipeline; resolution is a job that calls reconciliation and then merges.
- A merge moves the loser's records to the survivor, tombstones the loser with
  `merged_into_id`, and touches no facts. The lower ID survives. Diverging facts on the
  survivor, two dates of birth, are fine; picking decides the columns.
- Tombstones are permanent and never revived. A `GET` on a tombstone redirects to the
  resource that holds the tombstone's own `ep` record, for now: a split can move it.
- A tombstone keeps nothing that describes the resource, neither a label nor life dates,
  since they would outlive what is removed from the survivor.
- `position_successor`, the temporal statement that one position replaced another
  (`tenures.md`), also blocks merges: a position is never merged with its successor.
  Nor is a territory or body merged with its ancestor.
- A split is an operation of its own, not the undoing of a merge. It takes the resource
  as it stands and moves the records named, with their facts, to a new resource with a
  fresh ID. A resource's own `ep` record never leaves, nor does a record of rigour's.
  The new resource needs what a create of it does.
- A label that only the moved facts back leaves with them, and the resource's is picked
  from the facts that stay. A label no fact backs stays, and so do its other columns,
  such as a position's size: nothing says which side they came from.
- `into` moves records to an existing resource instead, for one that a split forgot. The
  two must be marked distinct already, so that a mistyped ID moves nothing. The `ep`
  record of a resource never moves to one which that resource is marked distinct from.
- Jobs may split, as they may merge.
- What names the resource by a record follows the record. What names it by ID stays, a
  body's positions or a territory's children: no record says whose they are, so the
  caller moves them by writing them. A merge's audit event lists the rows it repointed.
- A split marks its two sides distinct. No merge, `same_as` or fold rejoins them, or a
  job's next run would, and a search for one's doubles leaves out the other. The mark
  stands for the two `ep` records, so it follows later merges. Both sides keep the marks
  the resource had before.
- Two resources that were never one can be marked distinct too, by a user or a job, for
  namesakes known to be two. Finding no match is not such knowledge. Only a user lifts a
  mark, whoever set it.
- A person that a human restricted or suppressed is neither merged nor split. A split
  person stays out of scope since the same day, so splitting does not hold data longer.
- A tenure states its person and position ends as (namespace, key) pairs, resolved to
  resource rows through the record table on read, so a merge that moves those records
  moves the tenure with no update. While a tenure names one of its records, a person or
  position is not deleted. How tenures are identified, folded and merged is in
  `tenures.md`.

## Open

Attach and merge rules

- Territory merges: what the hierarchy expansion checks. Position merges beyond the block
  list: same territory, same body, type mismatch.
- The body-position link is a column. Does it become picked from what records assert, so
  a body split takes its positions along?

Records over time

- Do stale records ever get retired, or stay on the resource forever with an old
  `updated_at`?
- Namespace conventions, since they are uncontrolled. For zavod: one namespace with
  canonical IDs, or one per dataset with source entity IDs.
- Expected merge rate once imports run, which decides whether record moves need to be
  cheap.
