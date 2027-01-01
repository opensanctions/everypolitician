# Wikidata holders of a country's positions

Run from `jobs/` with the cadre environment described under
[publishing to cadre](../../../pepkit/README.md#publishing-to-cadre). It needs no model.

```sh
python -m jobs.wd_holders mt --output /tmp/holders-mt.csv
python -m jobs.wd_holders mt --write --output /tmp/holders-mt.csv
```

The job imports everyone who by Wikidata holds or held one of a country's positions, with
their biography and terms. It is the other half of `wd_positions`, and
starts from what cadre holds: positions that have a QID and a type, and that cadre finds in
scope of a PEP rule. So run `wd_positions` and `position_alignment` first. It never writes
positions. `--limit` reads only some of them, and `--refresh` refetches Wikidata.

* People are only recognised by their QID. Someone cadre knows without one is created again.
* People who died over 5 years ago are left out, as are those born over 120 years ago with
  no date of death. cadre would delete their details. Someone with neither date is left out
  if their latest dated term was over 102 years ago.
* Terms come from the person's item (P39). What the office says of its holders (P1308) is
  only used for people whose own item doesn't mention the office.
* A term also gets the dates of the legislative term or cabinet it names, the date of the
  election, the constituency and political group, and the role of someone who stood in.
* Terms without any date are imported, although cadre takes their holders to be in office.
  The report marks them `undated`.

Runs can be repeated: known people and terms are refreshed. A term that Wikidata has moved to
another person or position is reported and left alone.

The report has a row per term. `person_action` and `decision` are `create`, `update` or
`skip`, with the `reason`. In a dry run they say what would happen. cadre may still fold a
new term into one it has from another source, and `tenure_id` then names that one.
