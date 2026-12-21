# Wikidata territories

Run from `jobs/` with the job dependencies, cadet and pepkit installed. The
target needs the roots from `territory_base`. Set `CADRE_API_TOKEN` to an
account with `data-viewer` for inspection and also `policy-editor` for writes.
Keep the token out of command history. The examples share a local pepkit
database with other jobs. PostgreSQL must already have that database.

```sh
export CADRE_API_URL=https://api.test.everypolitician.org
export PEPKIT_DATABASE_URL=postgresql+psycopg:///pepkit
python -m jobs.wd_territories de fr mt --output .cache/territories
python -m jobs.wd_territories mt --write --output .cache/territories
```

Inspection is the default. Without `--output` the job writes CSV to stdout.
Progress and counts go to stderr. Use `--help` for configured countries.
The current specifications cover the 27 EU member states.
`--eu27` checks that all 27 specifications exist before it makes any requests.
Use `--refresh` to fetch fresh Wikidata items and SPARQL results. Cadre reads
are always live. Keep the pepkit cache separate from cadre. A file URL like
`sqlite:////tmp/pepkit.db` also works.

## Review an inventory

The CSV describes the state before publication. A row is eligible when
`status` is `active` and `issue` is empty. The job includes small territories
and those without population. Inspect `observed` for the date of the selected
P1082 value and `population_review` for undated figures or differences from
cadre. The 50,000 count is for review. Cadre applies the exposure rules.

`parent` and `alternatives` contain Wikidata QIDs. `cadre_parent_id` is
cadre's numeric ID. Resolve conflicting parents and classes in the source
or specification before rerunning. The job holds children of unresolved
parents. Check stderr for official codes without matches and existing
territories outside the inventory. Neither triggers a deletion.

## Check municipal coverage

Export the relevant national worksheets from the [Eurostat LAU workbook](https://ec.europa.eu/eurostat/web/nuts/local-administrative-units)
as UTF-8 CSVs in one directory. Name them by lowercase country code, such
as `ee.csv`. Keep the header and the full `EU LAU CODE` and
`LAU NAME NATIONAL` columns, including country prefixes and leading zeros.
`PERIOD` and `POPULATION` are optional. Commas and semicolons are accepted.
Keep the release date in the directory name. A release may contain data
from an earlier year.

```sh
python -m jobs.wd_territories de dk ee fr lu lv si \
    --lau .cache/lau-2026 --output .cache/territories
```

Each `<country>.lau.csv` shows both sides of the comparison. Look for absent
or ambiguous identifiers, duplicate codes and differences across the 50,000
threshold. The comparison never creates a territory or changes a population.
For Lithuania and Malta, Wikidata's ISO subdivision codes do not correspond
to the LAU codes. Inspect these two countries without `--lau`.

## Publish and resume

`--write` accepts only the test URL above or a local cadre on plain http. It rebuilds the inventory on every
run. Editing the CSV has no effect. New territories get a Wikidata record,
parent, level, status, names and aliases. The job fills missing populations.
It preserves rigour names and existing populations. It keeps existing parent
links, except to move a unit into a tier inserted below its current parent; the
CSV marks such a unit `refine`, and a rigour territory is never moved. Any other
parent change is held as a `cadre parent conflict`. A normal rerun sends
sourced names and aliases again for finer units. No run merges
territories, retires facts or changes a territory's status.

After an interruption, repeat the country selection with `--write --resume`.
Cadre supplies the restart state. The job skips resolved existing units
except to fill missing population. For a full refresh of names omit
`--resume`.

```sh
python -m jobs.wd_territories de fr --write --resume --output .cache/territories
```

The job finishes each parent kind before publishing its children. The
default six workers share a budget of nine cadre requests per second.
Adjust concurrency with `--workers` and pacing with `--rate`. Other jobs
sharing pepkit's host budget can reduce throughput. A 429 response defers
further requests through the cache. Persistent errors stop the run and
previously accepted writes remain in cadre.

The job checks returned facts and reads the hierarchy back after each
country. Verification checks identity, level, status, population and parent.
Run inspection again to get a CSV with the newly assigned cadre IDs.

## Country specifications

A territory is an area with its own government, or a state administration with
a named head, elected or appointed. Every such tier is included, however small;
cadre's rules apply population thresholds. Units governed by function or by
community, such as water boards, language communities or intermunicipal
bodies, are bodies, not territories. Statistical units with no government of
their own are neither.

Each `countries/<code>.yml` names a rigour country and describes its
government kinds, levels and preferred parent kinds. Use direct P31 classes,
rigour anchors or reciprocal P150 and P131 links for discovery. A QID
override or exclusion needs a reason. Keep historical candidates visible in
the report. Their publication requires a separate decision.

Use `wikidata_country` for a country QID already associated with the same
rigour and cadre record, as in Denmark. `former_classes` names classes that
signal former units. A future inception date also keeps a unit out of the
current tree. A kind's `required_identifier` requires one unique current
Wikidata code. France uses P374 to hold former communes with no end date.
This rule applies even when no comparison CSV was supplied.

For intermunicipal bodies, `membership` associates official identifiers with
the administrative codes of member communes. The dated CSV has one row per
distinct combination of body and parent codes. Preserve leading zeros.
The source and extraction instructions for France are in `countries/fr.yml`.
The job selects the narrowest shared government consistent with Wikidata
and holds ambiguous or conflicting matches for review.
