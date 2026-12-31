# Mayors and councillors of a country's municipalities

Wikidata has an item for the mayor and one for the councillors of nearly every
municipality in some countries. They are all alike, so this job creates them by rule, with
their position type, and asks no model. Run it before `wd_positions`, which skips
whatever cadre holds by then and brings in the rest.

Run from `jobs/` with the cadre environment described under
[publishing to cadre](../../../pepkit/README.md#publishing-to-cadre). cadre needs the
country's municipalities from `wd_territories` first.

```sh
python -m jobs.wd_municipal fr --output /tmp/municipal-fr.csv
python -m jobs.wd_municipal fr --write --output /tmp/municipal-fr.csv
```

Mayors (Q382617) become `government.head`, and municipal councillors (Q15113603)
`legislature.member`. Someone has to hold the office on Wikidata, and its P1001 has to be
one municipality that cadre holds. An office is skipped, with the reason in the report, if
its place has another of the same class, or if cadre already has a position of that type
there. No bodies are created: Wikidata's say no more than the municipality does.

A repeated run skips what is in cadre, so an interrupted one is resumed by running it
again. Read the report of a dry run before writing: other countries use the two classes
less strictly than France does.
