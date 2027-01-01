# Wikidata leaders

Imports the leadership of state-owned enterprises, parties and sports bodies. It works on
bodies that cadre already holds as `soe`, `party` or `sports`, and never changes them.
`wd_bodies` brings them in and `body_alignment` types them.

Run from `jobs/` with the cadre environment described under
[publishing to cadre](../../../pepkit/README.md#publishing-to-cadre).

```sh
python -m jobs.wd_leaders de mt --output /tmp/leaders-preview
python -m jobs.wd_leaders de --type soe --body Q658270 --output /tmp/kfw
python -m jobs.wd_leaders de mt --write --output /tmp/leaders-import
```

Runs preview by default. `--all` takes every country, and `--type` and `--body` narrow a run.
Positions without a Wikidata item are named by a model, in previews too. This needs
`ANTHROPIC_API_KEY`, or the key for whichever provider `--model` names. Review rows list the
titles that the model supplied itself.

## Where leaders come from

- The statements on a body: P169, P1037, P488, P3975, P5052 and P3320. P2868 can narrow the
  role, for example to treasurer.
- P39 on people, if P108, P2389 or P102 names the body, and the holders of an item of its own
  for the position. Ordinary membership of a party confers no position.
- Past and present terms are kept with their citations, unless Wikidata deprecates them.

## Types

The roles and their position types are in `data/roles/`, one file per body type. A role has a
type only if it leaves no doubt. A director leads a state-owned enterprise, for example, but
not beside a chief executive. All other positions stay untyped for `position_alignment`.

Most parties call their leader the chair, and Wikidata states the two apart. They become one
position if a person's term starts or ends in both in the same month (or year, if no month is
known), and no two people held them at the same time. If cadre already has two positions, they
are left and a `review` row names both, for a person to merge.

## Records

A position groups the statements for one role in one body, with their GUIDs as records under
`wikidata-soe-seat`, `wikidata-party-seat` or `wikidata-sports-seat`. P39 statements use
`wikidata-p39`, shared with `wd_holders`, P1308 uses `wikidata-p1308`, and other ties of a
person use `wikidata-org-role`. A position's own QID takes precedence. So a run can be
repeated, and statements that disappear are flagged and stay.

## Reading the report

A row has the cadre ID once it is written. `review` rows have the evidence and a reason:
unknown roles, conflicting dates, a term from before the state owned the enterprise, or a body
without any leader on Wikidata.
