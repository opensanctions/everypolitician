---
description: Exposure — which rules of which regimes apply to a position, a tenure or a person, what each regime says about them over time, and how long their data is kept. The decisions and the why; the mechanics are in cadre/logic/exposure.py.
date: 2026-12-13
tags: [exposure, regime, rule, retention, tenure, person, territory, topics, logic]
---

# Exposure

Exposure is the answer to five questions: which rules apply to a position, which
apply to a tenure and what state each is in, which regimes apply to a person, and how
long the data on a tenure and on a person is kept. It is computed from what the model
already holds: the regimes and their rules, position types, territories, and the
picked columns of positions, tenures and persons. Topics are derived beside it, from
the same policy data.

Exposure replaces zavod's `stateful/positions.py`, which gives each position a reviewed
`is_pep` flag and a period after office chosen by topic. Its consumers are the admin UI,
the zavod positions framework and the exporter.

## Rules

PEP status

- There is no `is_pep` flag, stored or reviewed. PEP status is computed from the
  regimes alone, and which regimes matter is chosen by the customer at query time.
- A person is a PEP under a regime when any window of theirs under that regime is
  exposed; a person whose windows are only retained is the former PEP a customer may
  still treat as one.

Regimes are tags

- Under each regime a tenure's window follows that regime's text alone. The regime
  requires PEP treatment until `ended_on` plus `after_office_minimum` and permits it
  until `ended_on` plus `max_retention`; a null in either column means no end. The
  window is `exposed` while required, `retained` while only permitted, else `lapsed`.
- No regime's window depends on another regime. Which regime makes a position
  relevant is a tag on the position; it never decides what the data holds.
- The customer's regime filter narrows a person's regimes and nothing else.

Retention

- A tenure is retained until the end of its longest window: `ended_on` plus the
  longer of a rule's `after_office_minimum` and `max_retention`, over every rule of
  its position, whichever regime it belongs to. A national rule longer than FATF's
  holds, and retention never ends before a regime's minimum has run.
- A null in either column has no end, so a rule with one retains the tenure
  indefinitely, cut only by the system rules. A regime that sets no end to PEP
  status, such as Canada's foreign limb, is honoured over FATF's house windows.
- A tenure whose position no rule covers is never retained, held or not. Its tags
  are shown, but it keeps nobody in the export.
- A person is retained while any tenure of theirs is, cut by the system rules. The
  exporter keeps a person while they are exposed or retained under some regime and
  neither restricted nor suppressed (`export.md`). What happens to
  a person no longer retained or discarded is in `removal.md`.
- Retention is computed over every rule and is not filterable.

Rules and territories

- A rule applies at the levels it lists.
- `min_population` constrains the territory further; in practice it applies only to
  cities. It is tested against the position's own territory.
- Scope, relative to the regime's issuer:
  - `domestic`: the territory is the issuer or lies within it, at any depth. The
    members of the European Union lie within `eu` for this purpose, though rigour does
    not make them its children.
  - `foreign`: any other territory.
  - `io`: a territory at the international or supranational level, such as `zz`, `un`
    and `eu`.
  - `any`: no territory constraint.
- `domestic` and `foreign` are measured from the issuer, so a regime issued at the
  international level, such as FATF under `zz`, has neither: no territory lies within
  `zz`. Its rules use `any` and `io`, and cadre refuses the other two. FATF's own split
  is measured from the jurisdiction that applies the standard, which cadre does not
  know.

Tenures

- Undated tenures are exposed and used.
- Exposure reads the picked columns and never the dates behind them. A tenure's end,
  for every window and for retention, is its picked `ended_on` (`tenures.md`). A
  `current` status never keeps a window open past it: a tenure known only from a
  declaration date lapses after the minimum period while its status may still read
  `current`.
- A tenure whose start date is after the day asked about has no windows and retains
  nobody.
- A tenure in a historical position has no windows and retains nobody.

System rules

- System rules sit above every regime and discard a person who died more than 10
  years ago, was born more than 120 years ago with no known death date, or was born
  less than 18 years ago. A discarded person has no regimes and is not retained. The
  three periods are constants in code.

Topics

- A position's topics are those of its position type, those of its body type, and one
  for the level of its territory: `gov.igo` at the international and supranational
  levels, `gov.national`, `gov.state` at the regional and subregional levels,
  `gov.muni` at the municipal and submunicipal levels. The body type is the position
  type's, else that of the body the position sits in, so an unaligned position in a
  typed body carries the body's topics and no rules.

Computation

- Exposure is computed on read and not stored. Every answer below the position is for
  a day, today when none is given.

## Open

Retention

- Whether indefinite retention for rules with a null period needs a bound once a
  data protection impact assessment covers it: EU and GB rules leave
  `max_retention` null, so every former PEP in their scope is kept.

Territories

- Overseas territories: Greenland sits under Denmark, so the chain makes it
  EU-domestic; the membership constant does not change that.
- Whether the EU step moves into rigour as a parent, or into the territory job.
- Whether exposure tags each window domestic, foreign or international organisation
  relative to a jurisdiction the customer passes in, as FATF's treatment split needs
  (foreign PEPs always get enhanced measures, domestic and international organisation
  PEPs only in higher-risk relationships), and what scope `any` becomes once that is
  decided.

Dates

- Two of zavod's date signals have no column to read from and stay open: a past
  dissolution date on the position ending a tenure without an end date, and a start
  date more than 40 years old with no declaration not being exposed. A dissolved body
  or position carries no date, so it cannot end a tenure.

API

- Record-key variants of the exposure endpoints, when a job needs them.
