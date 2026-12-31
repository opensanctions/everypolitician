---
description: Conventions of the HTTP API — addressing by id, record key or code, write semantics, merges, reads, the error body — and the questions still open.
date: 2026-12-15
tags: [api, http, records, errors, pagination, merging]
---

# API

What the API does the same way for every resource. The routes, parameters and shapes
themselves are in the OpenAPI document (`/docs`), whose description states these
conventions for API clients, and the shapes in `cadre/shapes/` carry the meaning of
every field. cadet's README says the same from a job author's seat.

## Rules

Addressing

- Everything sits under `/api/1`. Resources are plural in paths and carry integer IDs:
  `GET /territories/12`. The `ep-territory-12` form is the export's entity ID, not the
  API's.
- Every record-addressed resource (territories, bodies, positions, persons, tenures) is
  also addressed by any of its records: `GET /territories/r/wikidata/Q985`. On creation
  a resource gets an `ep` record holding its own ID, so `/r/ep/12` and `/12` are the
  same thing. Namespace and key formats are in `cadre/keys.py`.
- Body types, position types, regimes and rules are reference resources: they carry no
  records, their code is the primary key and the only address, and references between
  them are codes. A regime's issuer is a territory, so it is a record.

Writes

- Writes are `PATCH /<resource>/r/{namespace}/{key}`, or `/{code}`: a key nothing holds
  creates and answers 201; otherwise the holder is updated and the answer is 200. The
  application's IDs are never minted by a client, so a write to an unknown `ep` key is
  404.
- A user account may also create with `POST /<resource>`, which mints only the `ep`
  record (`identity.md`); jobs always create by key.
- A write changes only the fields it gives, as in JSON Merge Patch, so several jobs can
  write one resource, each sending only what it knows. Records are only ever added by a
  write.
- References to other resources in a body are records, never IDs. `same_as` attaches
  further records, merging the resources that hold them first.
- A write route commits once, after the logic ran; a failure anywhere leaves nothing
  behind.
- `DELETE` removes a resource and all its records; the keys are free afterwards. A
  delete is refused while any row still refers to the resource, by ID or by one of its
  records.

Merges and splits

- A tombstone is never listed. A `GET` on one redirects to the survivor; any other call
  by that id is 409 naming it. Calls by record key never reach a tombstone, since its
  records moved. Which merges a rule refuses is in `identity.md` and `tenures.md`.
- The redirect is temporary, since a split can give the tombstone another target.
- `POST /<resource>/{id}/_split` names the resource by ID, since the caller decides about
  the resource as it read it. A repeated call is 409: the records have moved.
  It answers 201 with the new resource, or 200 with the one that `into` names.

Authentication and authorization

- Every call needs an account, named by a job's bearer token or a user's IAP
  assertion, whose roles permit it. Accounts, credentials and roles are in
  `security.md`.

Reads

- Every read includes the resource's `records`. `updated_at` moves on every write;
  `changed_at` only when a value differs from what was stored or a record is newly
  attached, so a consumer can tell a touch from a change. Every timestamp is the
  database's, so the timestamps of one write agree.
- Single reads and write responses embed the resource's live facts across all its
  records; lists don't.
- Lists take `limit` and `offset` and answer `results`, `total`, `limit`, `offset`, in
  ID order unless a `sort` is given. A list filter is a query parameter that can
  repeat: values of one parameter are alternatives, different parameters must all
  hold. A code nothing holds matches
  nothing, an empty page rather than 404.
- Territories, positions, bodies and persons take `q`, a search of the reconcile index
  (`reconcile.md`): every word must prefix a word of its names, record keys or
  neighbours' labels. It filters and does not rank.
- A sorted list reads its key in `order`, `asc` unless `desc` is given; the ties it
  falls back to never turn. Sorting serves the admin's tables, so the direction a
  column starts in is the site's choice. ID order stays the default so a client
  paging through a list while others write does not skip rows.
- Territories, positions, bodies and persons take `sort`: `changed`, `created` or
  `label`, a missing label last either way. Ties fall back to label, A to Z, then ID,
  since a job's bulk writes share one timestamp.
- The person list takes `status` and the tenure list takes `person_status` to filter
  by the holder's stored status: `active`, `pending`, `removed`, `restricted` or
  `suppressed`. A pending holder can have a current tenure.
- A tenure list takes `sort`: `start` or `end`, the term's dates standing in for the
  tenure's own; an undated start is last either way and an open end counts as the
  latest. `person` and `position` sort by that end's label, so a list of one end's
  tenures can sort by the other. Ties fall back to start, newest first, then person,
  position and ID.

Errors

- Every non-2xx response has one body: `detail`, one sentence, and `errors`, a list of
  `{loc, msg, type}` items naming the fields concerned, empty when none can be named.
- 400 is a request the API will not apply, whether malformed (validation, not 422) or
  breaking an integrity rule. 404 is an address nothing matches. 409 is a record held
  by another resource, a refused merge, or an account change that would leave no
  enabled admin. 401 is a call without a valid credential, or by a disabled account.
  403 is a call the account's roles do not permit. 500 says nothing beyond "internal
  server error".

Resources

- Territories: `jobs/territory_base` writes rigour's set and is the truth for their
  names. The `parent` filter lists the territories directly below, not every one under
  it.
- A body's terms form a single calendar, addressed by body ID and listed
  newest first. A data editor adds a term by POST and deletes it by term ID.
  Terms have no records. A conflicting start returns 409 (`terms.md`).
- Persons: the `territory` filter reads the territories the reconcile index records for
  a person, so a position moved to another territory reaches its holders with the
  sweep. Only admin restricts, suppresses or releases a person (`removal.md`).
- Reference resources: `jobs/regime_data` owns their data, writing `data/` whole and
  deleting what the files no longer list.

## Open

Writes

- How a record leaves a resource: a `DELETE` on the record, or only through a split.

Reads

- Whether reads embed the parent or related resources, or only IDs.
- Whether `records` on every read stays cheap once resources carry dozens of them.
- Whether the `territory` filter on positions and bodies should reach every territory
  below the given one, as it does on persons, rather than match it exactly. To be
  settled by what the jobs and other clients find easier to use.
- Once search ranks, whether a list with `q` reads in relevance order by default, and
  whether `relevance` becomes a `sort` value.
