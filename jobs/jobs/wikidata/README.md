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

The [positions job](../wd_positions/README.md) imports every office of one
country, untyped, for alignment.

## Person research

```sh
python -m jobs.wd_person Q115671639 --positions --dry-run --output /tmp/person-preview
```

Omit `--dry-run` to write the person and their positions. The optional
`--positions` flag includes reverse searches for body seats and officeholder
statements. To expand implicit roles the job requires a classified body in
cadre and a role vocabulary for its type. Other bodies and other holders
go to the follow-up report. Standalone offices retain the territory checks
used by the P39 importer. Without `--positions` the job writes biographies only.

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

Screen the full candidate register without writing to cadre.

```sh
python -m jobs.wd_io_screen --output /tmp/io-screen
```

The register in `intl_orgs.csv` contains the 197 gov.igo entries from
zavod's international organisation list. The screen records candidate
bodies, office links and people with qualifying statement patterns.
It includes weak links such as representatives *to* a body. Verify the
actual institution, title and holder before approving a role. Supply
`--zavod-statements /path/to/statements.pack` for a comparison against
a local wd_soe snapshot using its organisation and role IDs.

The importer's `--all` covers the reviewed subset with configured roles.
Pass one or more of `eu`, `un`, `zz` or use `--all`. To expand the registry
in `wd_io.py`, check the institution, its scope, head property, office QID
and generic titles on Wikidata. Specify any additional organs directed by the
same office explicitly. The job checks the direction links at import time.
P17 often names a host country and never selects a registry entry's territory.
The Commission has a president and a separate secretary-general. At the UN
the secretary-general heads the organisation.

## Appointment evidence

The reader combines organisation seats, P1308 officeholders, dedicated
and scoped P39 statements, and P108, P463, P1416 or party P102 statements
qualified with a recognised role (P39 or P2868). Bare ties and uncertain
roles are leads. Explicit acting or interim markers require review.
A person holding a generic office needs a clear organisation. A dedicated
office can group evidence from several directions.

The existing summary CSV remains available. With `--output`, each scope
also has a directory of research reports. The person job writes these files
directly to its output directory.

| File | How to use it |
| --- | --- |
| organisations.csv | Inspect classification, territory and source relationships. |
| positions.csv | Check roles, office QIDs and proposed alignments. |
| appointments.csv | Inspect each statement, its dates, citation and resolved tenure ID. |
| reconciliation.csv | Compare claims for the same holder and role with observed cadre IDs. |
| leads.csv | Follow up other holders, unresolved links, conflicts and skipped evidence. |
| coverage.csv | Compare source paths, including people and positions unique to one path. |

A shared start month can corroborate service even if one end is missing.
Different days in the same field conflict. Year-only and undated evidence
can remain separate. Only cadre folds new keys. Replaying a known key
updates facts and does not trigger a new fold. Compare source dates even
when two statements already resolve to the same tenure. No job requests
explicit tenure merges. Count distinct tenure IDs across paths because
one stored tenure can have several sources.

## Review and replay

Wikidata imports keep distinct spellings of names, aliases and name parts.
Within each property, compare spellings after FollowTheMoney cleaning. For
an exact match keep only English (`eng`) if available, otherwise only the
multilingual default (`mul`) if available. When neither exists, keep all
supported language tags. A Russian name can still match a `mul` alias.

For birthplaces, descriptions, constituencies and political groups,
each distinct source value gets one translation. English comes first, then
Wikidata's multilingual default (`mul`), then rigour's preferred languages.
Remaining ties use Wikidata language tag order. Reimporting a record retires
surplus translations from the same job and account on that record.

Only bodies with publishable terms enter the party and international imports. Both directions
of appointment evidence are retained, including historical terms. Cadre
decides which sources describe the same tenure. QIDs use `wikidata`. The
statement namespaces are `wikidata-party-seat`, `wikidata-io-seat`, `wikidata-soe-seat`,
`wikidata-p39`, `wikidata-p1308` and `wikidata-org-role`. A generated position groups statement records by body and
role. A dedicated office retains its QID.

Inspect review rows for unmapped roles, competing links, imprecise dates
and alignment decisions. Count distinct published tenure IDs for stored terms.
Run another preview with the same inputs to check the resolved IDs. The live
cadre reads use cadet. Source queries and items use pepkit's seven-day cache
and shared cooldowns. Use `--refresh` for fresh source evidence.

## Legislative terms

Collect terms from Wikidata into the shared `data/terms.csv`, then add
them to cadre's body calendars.

```sh
python -m jobs.wd_terms
python -m jobs.wd_terms.load            # preview against cadre
python -m jobs.wd_terms.load --write
```

The committed CSV holds one row per term and body, from 1945 to today,
with both dates and one start per month. A term Wikidata files on a whole
parliament goes to its houses, except upper houses that renew on their
own cycle; `TOGETHER` lists those elected with the lower house. The loader
finds bodies by their `wikidata` record. Its report marks rows cadre holds
no body for, and rows refused (409) because the body's start month is taken.
