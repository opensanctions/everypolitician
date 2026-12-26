---
description: Removal — what cadre may hold about a person, the five states that say so, and the deletion that follows when it may hold only a skeleton.
date: 2026-12-20
tags: [removal, data-protection, gdpr, scope, person, exposure, status, tenure]
---

# Removal

What cadre stores about a person and what it exports are separate questions. The
regimes' windows decide the export (`exposure.md`, `export.md`). This document
covers storage: cadre holds a person's data while they are alive and in scope,
throws away the details of the dead, the suppressed and the irrelevant, and keeps
a skeleton of them so that the same person is recognised when a source brings
them up again.

## Rules

Principles

- The details of dead people are thrown away.
- The details of suppressed people are thrown away.
- Data about everybody else who holds or held a covered office is kept.
- A person who is out of scope but keeps coming up from sources is held as a
  skeleton, so they are recognised and not assessed again.

States

- A person is in one of five states.
  - `active`: alive and in scope. Everything is held.
  - `pending`: everything is held, and cadre knows the day it will delete it.
  - `removed`: only the skeleton is held.
  - `restricted`: a human opened a dispute. Everything is held, and shown only
    to callers who may decide about the person.
  - `suppressed`: a human upheld an erasure or an objection. Only the skeleton
    is held, and writes to the person are refused.
- The skeleton is the person row, its records, the tenures and the life dates.
  It has no label and no facts.
- The state says what cadre may hold; the skeleton is the condition of the data
  that follows from it. A person who has just returned to `active` is empty
  until a job sends their facts again.
- The state never reads facts. It is computed from tenures, positions, life
  dates and one stored date, all of which the skeleton keeps, so a removed
  person can come back.
- The sweep in `cadre reprocess` stores `active`, `pending` and `removed`. A
  new tenure or a position's alignment takes effect at the next sweep.
- Every new person starts `pending`: they have no tenure yet.

Scope

- A person is in scope while any tenure of theirs is in a position that a rule
  covers, or in one not yet assessed.
- Scope ignores dates. A former holder of a covered office stays in scope for
  life, after every regime window has lapsed, and a tenure still to start counts.
- A position is not yet assessed while it has no type or the type
  `unclassified`. Its holders are in scope, with no clock.
- A position of any other type that no rule covers in its territory is out of
  scope: `other_position`, `not_a_position`, an honour.
- A historical position is out of scope whatever its type.
- A tenure whose position record no position holds puts nobody in scope.
- A person with no tenures is out of scope.

Pending

- Two things make a person pending, each with its own clock. When a clock runs
  out the person is removed. Where both run, the earlier end counts.
  - Death: five years from the date of death, read from the life dates.
  - Out of scope: 90 days from the day the person was first found out of scope.
- The out-of-scope day is stored on the person. A new person gets the day of
  their creation. The sweep clears it when a tenure puts the person in scope and
  sets it on the day it next finds them out. Importing the person again does not
  move it.
- Death is not a state of its own.

Removed with no clock

- A person born more than 120 years ago with no death date is presumed dead and
  removed.
- A person born less than 18 years ago is removed.
- Neither is exported or kept by a tenure. The periods of the three life-date
  rules are constants in code.

Removal

- The sweep slims a removed person: it deletes their facts and label. Deletion
  is hard, since retiring keeps the row and would keep the data.
- Records and tenures stay, and so do the life dates at full precision, since
  the death and age rules and the tenures' ends read them: a year reads as its
  last day, so a coarsened date would move the day of removal later and bring a
  removed person back.
- A removed person accepts writes. A new tenure or a position's alignment that
  puts them in scope makes them `active` at the next sweep, and jobs send their
  facts again.
- Facts that a job sends for a removed person are stored until the next sweep
  deletes them. They are not refused at the write: facts that arrive before the
  tenure that brings the person back must survive. Nothing of a removed person
  is exported or indexed meanwhile.

Decisions

- A human can override the computed state.
  - `suppressed`: the person has made a successful claim under the GDPR, an
    objection (Art. 21) or a request for erasure (Art. 17), and cadre must stop
    processing their data and remember not to process it again. It ends only on
    a re-assessment, which a change in the person's exposure justifies.
  - `restricted`: the person contests the accuracy of their data, or has
    objected and the objection is not yet decided (Art. 18). It is temporary,
    ending when the dispute is resolved, into the person's computed state or
    into suppression.
- `restricted` and `suppressed` outrank the computed state: the sweep never
  overwrites them. When a decision is lifted, the person takes the computed
  state at once.
- Only admin sets or lifts a decision; jobs never do.
- `person` stores the state and nothing else about a decision. Who decided, when
  and why is the decision's audit event, its note the reason (`audit_log.md`).
  The note carries no personal data, so that scrubbing the person's events keeps
  the record of the decision.
- A merge involving a restricted or suppressed person is refused: it would move
  records, and the facts on them, into or out of a person a human has decided
  about.
- So is deleting one: it frees the records, and the next import would recreate
  the person as if nothing had been decided.

Suppression

- Suppression slims the person at once and refuses any write to the person
  afterwards. Records and tenures stay.

Restriction

- A restricted person accepts writes, and their data is kept. Their facts cannot
  be retired.
- Callers who may not decide about a restricted person see only their id, state
  and records: no label, life dates, facts or exposure, and no place in lists.
- A restricted person stays in the reconcile index. With a dispute open, landing
  new data on the right person matters more than ever. A reconcile hit shows a
  caller who may not decide the same id, state and records.
- The sweep skips a restricted person: restriction can exist to stop the data
  being erased.
- Tenures naming a restricted person stay readable to every caller, with the
  person's record key and the tenure's dates. This may be revisited.

Tenures and continuity

- Tenures, with the facts that date them, are kept in every state and can always
  be written. They are what scope is computed from, so a new office lands on the
  person's records and is seen whatever the person's state.
- The person row and its records survive every state, so a job that writes by a
  known key reaches the same person. A job that brings the person under a new
  key creates a new person.

Reconcile

- Every person with a label is in the reconcile index unless they are removed or
  suppressed: active, pending and restricted persons are.

## To build

- A new tenure that would expose a suppressed person flags them for
  re-assessment; they stay suppressed until a human lifts the decision.

## Open

Scope

- Whether there is a limit on how long the holder of a position not yet assessed
  is kept, or the size of that backlog is watched instead.

Skeleton

- Whether a removed person who was never in scope keeps their life dates, or
  they are kept only where the death and age rules need them.

Audit log

- What removal does to the audit log events that touched the person
  (`audit_log.md`). One candidate: null each event's request body, which carries
  the personal data, while the event itself stays, so who changed what remains
  visible.
