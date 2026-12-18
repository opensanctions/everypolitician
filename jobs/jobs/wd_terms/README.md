# Legislative terms

Collects terms from Wikidata into the shared
[`data/terms.csv`](../../../data/terms.csv), then adds them to cadre's body
calendars.

```sh
python -m jobs.wd_terms
python -m jobs.wd_terms.load            # preview against cadre
python -m jobs.wd_terms.load --write
```

The committed CSV holds one row per term and body, from 1945 to today, with both
dates and one start per month. A term Wikidata files on a whole parliament goes
to its houses, except upper houses that renew on their own cycle; `TOGETHER`
lists those elected with the lower house. The loader finds bodies by their
`wikidata` record. Its report marks rows cadre holds no body for, and rows
refused (409) because the body's start month is taken.
