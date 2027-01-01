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
The current specifications cover the 27 EU member states and Åland.
`--eu27` checks that all 27 specifications exist before it makes any requests.
Use `--refresh` to fetch fresh Wikidata items and SPARQL results. Cadre reads
are always live. Keep the pepkit cache separate from cadre. A file URL like
`sqlite:////tmp/pepkit.db` also works.

## Review an inventory

The CSV describes the state before publication. A row is eligible when `issue`
is empty and `status` is `active` or `dissolved`. `change` says what a run alters
about a published territory: a move, a level, or that it has been dissolved. The
job includes small territories and those without population. Inspect `observed` for the date of the selected
P1082 value and `population_review` for undated figures or differences from
cadre. The 50,000 count is for review. Cadre applies the exposure rules.

`parent` and `alternatives` contain Wikidata QIDs. `cadre_parent_id` is
cadre's numeric ID. Resolve conflicting parents and classes in the source
or specification before rerunning. The job holds children of unresolved
parents. Check stderr for official codes without matches and existing
territories outside the inventory. Neither triggers a deletion.

## Publish and resume

`--write` publishes to the cadre at `CADRE_API_URL`. It rebuilds the inventory on
every run. Editing the CSV has no effect. New territories get a Wikidata record,
parent, level, status, names and aliases. The job fills missing populations.
It preserves rigour names and existing populations. It keeps existing parent
links, except to move a unit into a tier inserted below its current parent, or
out of a parent that has been dissolved. Any other parent change is held as a
`cadre parent conflict`. A unit gets the level of its tier, and the status
`dissolved` once Wikidata gives it an end date. rigour decides the level, parent,
status and names of its own territories, and a run never changes them. A normal
rerun sends sourced names and aliases again for finer units. No run merges
territories or retires facts.

After an interruption, repeat the country selection with `--write --resume`.
Cadre supplies the restart state. The job skips resolved existing units
except to fill missing population. For a full refresh of names omit
`--resume`.

```sh
python -m jobs.wd_territories de fr --write --resume --output .cache/territories
```

The job finishes each parent kind before publishing its children. Errors
that persist stop the run, and previously accepted writes remain in cadre.

The job checks returned facts and reads the hierarchy back after each
country. Verification checks identity, aliases, level, status, population and parent.
Run inspection again to get a CSV with the newly assigned cadre IDs.

## Country specifications

A territory is an area with its own government, or a state administration with
a named head, elected or appointed. Every such tier is included, however small;
cadre's rules apply population thresholds. Belgium's communities count, as their
parliaments pass laws for an area. Units governed by function, such as water
boards, are bodies, not territories. Statistical units with no government of
their own are neither.

The level says what kind of government a tier has, so that a rule means the same
in every country:

- `regional`: an assembly that passes laws, or an autonomous state.
- `subregional`: any other tier between the state and the municipality, elected or
  appointed.
- `municipal`: the basic local authority. This includes a city that also holds the
  powers of the tier above, such as Prague, unless it is a law-making state, such
  as Berlin.
- `submunicipal`: a governed part of a municipality.

A child may have the level of its parent, as an Italian autonomous province in its
region does. It can't be above its parent.

Dissolved units with an end date, on the item or on its class, are published as
`dissolved`, because positions still name them. Their parent is the unit in use that last contained them, or else
the country. A unit that Wikidata calls former without an end date is held.

Each `countries/<code>.yml` names a rigour country and describes its
government kinds, levels and preferred parent kinds. Use direct P31 classes,
rigour anchors or reciprocal P150 and P131 links for discovery. A QID
override or exclusion needs a reason.

- `leaf` marks a kind that nothing is filed below. French communes stay under
  their department although their items name the arrondissement.
- `aliases` names a further item for the same place. Its QID goes on the territory,
  so that positions which cite it resolve.
- `populations` gives a figure, its date and its source where Wikidata has none. An
  unknown population meets no threshold.
- `successor` on a dissolved override says where the units that still name it
  belong.
- `sovereign` is the state that units name as their country where the root isn't
  one, as Finland for Åland.

Use `wikidata_country` for a country QID already associated with the same
rigour and cadre record, as in Denmark. `former_classes` names classes that
signal former units. A future inception date also keeps a unit out of the
current tree. A kind's `required_identifier` requires one unique current
Wikidata code. France uses P374 to hold former communes with no end date.

For intermunicipal bodies, `membership` associates official identifiers with
the administrative codes of member communes. The dated CSV has one row per
distinct combination of body and parent codes. Preserve leading zeros.
The source and extraction instructions for France are in `countries/fr.yml`.
The job selects the narrowest shared government consistent with Wikidata
and holds ambiguous or conflicting matches for review.
