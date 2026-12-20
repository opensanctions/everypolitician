# Wikidata positions of a country

Run from `jobs/` with the cadre environment described under
[publishing to cadre](../../../pepkit/README.md#publishing-to-cadre).

```sh
python -m jobs.wd_positions de --limit 500 --output /tmp/positions-de.csv
python -m jobs.wd_positions de --write --output /tmp/positions-de.csv
```

The job imports every held position of one country: items under Q4164871
that someone holds (P39) and whose P17 is the country, or, without P17, whose
P1001 lies in it. It adds no type,
so the positions wait for `position_alignment`. Each run skips the positions
that cadre already holds, so repeated runs with `--limit` continue the import.
`--refresh` refetches Wikidata and refreshes the positions already in cadre.

The territory follows the P39 importer: the P1001 jurisdiction, else P17. An
office whose territory does not resolve to exactly one cadre territory is
skipped. A new position sits in the one organisation it directs (P2389), else
the one it is part of (P361). The organisation is created untyped if cadre does
not hold it. Only items with a headquarters or a parent organisation count as
organisations. Places, classes, other offices and cadre territories never do.
