# Wikidata leadership imports

Run these commands from `jobs/`. Set `CADRE_API_URL` to the intended API and
`CADRE_API_TOKEN` to a job account secret. The server needs the territories
and types from `territory_base` and `regime_data`. Previews require read
access. For publication the account also needs `data-editor`.

```sh
export PEPKIT_DATABASE_URL=postgresql+psycopg:///pepkit
python -m jobs.wd_party mt --output /tmp/party-preview
python -m jobs.wd_io --all --output /tmp/io-preview
python -m jobs.wd_party mt --body Q684886 --write --output /tmp/party-import
python -m jobs.wd_io un --body Q7817 --write --output /tmp/io-import
```

These two jobs preview by default. Use `--write` after inspecting the CSV.
The [SOE job](../wd_soe/README.md) retains its original interface and needs
`--dry-run` for preview. With a single country or scope, repeat `--body` to
limit a run to specific eligible QIDs. Separate runs should use distinct
output directories. Omit `--output` to write CSV to stdout.

## Political parties

Pass EU country codes or `--eu27`. Discovery looks for parties and subclasses
of Q7278. It checks current country and class claims and excludes dissolved
parties. A domestic party branch needs a known local territory. Headquarters
and membership of an electoral alliance do not establish local scope.

P488, P3975 and P3320 describe chairs, secretaries-general and board members.
P2868 may narrow the role, for example to treasurer. P39 needs a dedicated
office or a recognised role qualified by the party (P108, P2389 or P102).
Ordinary membership and unrelated offices held on a party ticket confer no
party office. Chair and secretary titles alone leave the distinction between
leader and subordinate official open. Their alignment needs review.

## International organisations

Pass one or more of `eu`, `un`, `zz` or use `--all`. To expand the registry
in `wd_io.py`, check the institution, its scope, head property, office QID
and generic titles on Wikidata. Specify any additional organs directed by the
same office explicitly. The job checks the direction links at import time.
P17 often names a host country and never selects a registry entry's territory.
The Commission has a president and a separate secretary-general. At the UN
the secretary-general heads the organisation.

## Review and replay

Wikidata imports keep all supported languages for names, aliases and name
parts. For birthplaces, descriptions, constituencies and political groups,
each distinct source value gets one translation. English comes first, then
Wikidata's multilingual default (`mul`), then rigour's preferred languages.
Remaining ties use Wikidata language tag order. Reimporting a record retires
surplus translations from the same job and account on that record.

Only bodies with publishable terms enter these two imports. Both directions
of appointment evidence are retained, including historical terms. Cadre
decides which sources describe the same tenure. QIDs use `wikidata`. The
statement namespaces are `wikidata-party-seat`, `wikidata-io-seat` and
`wikidata-p39`. A generated position groups statement records by body and
role. A dedicated office retains its QID.

Inspect review rows for unmapped roles, competing links, imprecise dates
and alignment decisions. Count distinct published tenure IDs for stored terms.
Run another preview with the same inputs to check the resolved IDs. The live
cadre reads use cadet. Source queries and items use pepkit's seven-day cache
and shared cooldowns. Use `--refresh` for fresh source evidence.
