---
description: Removal — the states in which cadre stops processing a person's data because the legal justification for it has ended or is contested.
date: 2026-12-15
tags: [removal, data-protection, gdpr, retention, person, exposure, status, tenure]
---

# Removal

A new office can bring a person back into exposure. Cadre keeps the link to
their tenures even after it removes their personal facts. Grace gives editors
time to classify an office and reconcile its holders.

## Rules

Status

- Every new person starts in `grace`. The sweep updates the stored status from the
  person's exposure and the date. A new qualifying tenure or alignment takes effect
  in this status at the next sweep.
  - `active` means a rule retains the person.
  - `grace` keeps the person visible for review during the first 183 days without
    retention. A labelled person in grace can be reconciled, just like an active one.
  - `lapsed` follows expiry of grace. Lapse is switched off for now: a person
    nothing retains stays in `grace` and is never slimmed. Only a system discard
    lapses. A system discard for age or death goes
    directly to `lapsed` and keeps the same deletion deadline. Lapsed people
    stay out of reconciliation even when a job supplies a new name.
- Export checks exposure and retention on the day of export. Grace confers neither.
- A human can override the computed status.
  - `suppressed`: the person has made a successful claim under the GDPR, an objection
    (Art. 21) or a request for erasure (Art. 17), and cadre must stop processing their data and remember
    not to process it again. It ends only on a re-assessment, which a change in the
    person's exposure justifies.
  - `restricted`: the person contests the accuracy of their data, or has objected and
    the objection is not yet decided (Art. 18). The data is kept but not used. It is temporary,
    ending when the dispute is resolved, into the person's normal state or into
    suppression.
- `restricted` and `suppressed` are decisions, set and lifted by a human, and outrank
  the computed value: the sweep never overwrites them. When a decision is lifted, the
  person takes the computed value at once.
- Only admin sets or lifts a decision; jobs never do.
- `person` stores the status and nothing else about a decision. Who decided, when and
  why is the decision's audit event, its note the reason (`audit_log.md`). The note
  carries no personal data, so that scrubbing the person's events keeps the record of
  the decision.
- A merge involving a restricted or suppressed person is refused: it would move
  records, and the facts on them, into or out of a person a human has decided about.
- So is deleting one: it frees the records, and the next import would recreate the
  person as if nothing had been decided.

Tenures

- Tenures, with the facts that date them, are kept in every state and can always be
  written. They are what exposure is computed from, so a new office lands on the
  person's records and is seen whatever the person's state.
- Keeping them is the minimum needed to know that a person is out and to notice when
  they come back.

Continuity

- Continuity is a side effect of records: the person row and its records survive
  every state, so a job that writes by a known key reaches the same person. A job
  that brings the person under a new key creates a new person.

Lapse

- The clock starts on the day after the last day of retention. For a person
  never retained or discarded as a minor it starts on the creation date.
  Reimporting the person does not restart the clock.
- The sweep slims the person once 183 days have passed without retention.
- Slimming deletes the person's facts and label. Deletion is hard: retiring keeps the
  row and would keep the data. Records and tenures stay, and so do the
  person's life dates at full precision, since the system rules and the tenures' ends
  read them: a year reads as its last day, so a coarsened date would move the cutoff
  later and bring a lapsed person back as active.
- A lapsed person accepts writes. A new tenure that retains them makes them active
  again, and jobs repopulate their facts.
- Jobs that keep sending a removed person's facts store them until the next sweep
  deletes them again. The churn is accepted: nothing of a lapsed person is exported,
  and the data lives no longer than one sweep interval.

Suppression

- Suppression slims the person at once and refuses any write to the person
  afterwards. Records and tenures stay.

Restriction

- A restricted person accepts writes, and their data is kept but not used. Their
  facts cannot be retired.
- Callers who may not decide about a restricted person see only their id, status and
  records: no label, life dates, facts or exposure, no place in lists or reconcile.
- The sweep skips a restricted person: restriction can exist to stop the data being
  erased.
- Tenures naming a restricted person stay readable to every caller, with the person's
  record key and the tenure's dates. This may be revisited.

## To build

- A new tenure that would expose a suppressed person flags them for re-assessment;
  they stay suppressed until a human lifts the decision.

## Open

Lapse

- When to switch lapse back on (`LAPSE` in `cadre/logic/removal.py`), once the
  retention model is settled.

Audit log

- What removal does to the audit log events that touched the person (`audit_log.md`).
  One candidate: null each event's request body, which carries the personal data, while
  the event itself stays, so who changed what remains visible.
