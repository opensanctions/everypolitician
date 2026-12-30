---
description: The strategy behind cadre — the bet on automation, the floor and the deadline that set its scope, why zavod does not fit, and what is deferred.
date: 2026-12-30
tags: [pep, background, lifecycle, amlr, zavod]
---

# Background

What cadre is and the problem it addresses are in the README. This document holds the
strategy behind it.

## The bet

Incumbent PEP data providers rely on analyst teams of several hundred people and methods
they do not show, and no provider can claim completeness. We build no such team. The
question this application explores is whether a large number of API-bound LLM processes
can add up to the same analytical depth as an analyst team.

The constraints that come with that bet: automation and official sources, every fact
attributable to where it came from, and explicit statements of what is not covered.

## The floor

FATF plus our own methodology is the floor. We publish at least what it covers, whatever a
national rule says. Other regimes are tags on top that say which rule makes a position
relevant.

## The business clock

The EU AMLR applies from 10 July 2027. It makes coverage a checkable claim per Member
State and pushes the expected scope down into regional and local positions. The target for
the first half of 2027 is a first pass at non-elected positions: appointed national
officials, boards and management of state-controlled enterprises, and senior officials of
international organisations, EU first.

Independent testing gives a dated outside view of coverage: an EU-27 baseline in December
2026, then quarterly retests through 2027. Its gap tables are an input for ranking what to
cover next.

## Why not zavod

zavod is a functional architecture: no central database state, a flow of entity
statements from source to data product. That fits sanctions lists. For PEP data it runs
into four limits:

- Cross-verification between sources is limited, because nothing holds state across
  sources.
- One-off imports, such as a list of state-owned enterprises, are costly to do as
  crawlers.
- Retention diverges from publication. Sources publish office-holders while they are in
  office; we want to keep them for years after they leave.
- The set of PEP sources worth a maintained crawler is exhausted. Parliaments and asset
  declarations are done this way. What remains is a long tail of small sources gathered
  ad hoc.

## Downstream

The export becomes the source of the OpenSanctions `everypolitician` dataset, first in
place of mySociety's legislators, then subsuming OpenSanctions' Wikidata PEP sources
(`export.md`). Contributions back to Wikidata become pull rather than push: the Wikidata
community picks facts it wants to promote.

## Phasing

Some scope is deferred on feasibility, not excluded: companies controlled by regional or
local government, and research into family and associate networks beyond what sources
name. Relatives and close associates are a goal for a later version; the model holds no
relations between persons yet. No analyst team is the standing constraint, not a phase.
