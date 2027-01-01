# Wikidata bodies

Run from `jobs/` with the cadre environment described under
[publishing to cadre](../../../pepkit/README.md#publishing-to-cadre), and with
`ANTHROPIC_API_KEY`, or the key for whichever provider `--model` names.

```sh
python -m jobs.wd_bodies at mt --output /tmp/bodies
python -m jobs.wd_bodies at mt --write --output /tmp/bodies-import
python -m jobs.wd_bodies --all --write --output /tmp/bodies-import
```

The job brings in organisations that may be state bodies, parties or sports bodies, for any
country. It gives none of them a type: `body_alignment` does that, and `wd_leaders` then adds
the positions. It previews by default.

## What is a candidate

| `found_by` | On Wikidata |
| --- | --- |
| `marked` | classed as a state-owned or municipal enterprise, by P31 or P1454 |
| `parent` | P749 is a country, a region, a ministry, a government or an agency |
| `owner` | P127 is one of these |
| `statutory` | a central bank, regulator or public broadcaster |
| `party`, `sports` | a party or sports governing body that names a leader |

Each search runs once for the whole world. All but the first use the Wikidata dump on QLever.
The items are then checked again on their current claims.

`data/classes.csv` lists the classes that decide otherwise: `drop` leaves a body out, `review`
reports it, `local` is a form that only exists below the national tier, and `structure` is
left out if the state merely owns it, such as a castle without a director. Ministries are
dropped, as the leader that Wikidata names for one is often the minister.

## Where a body lies

The territory decides who is screened, so a doubtful one is reported and the body left out.

- A public body lies where its jurisdiction (P1001), or its owners and parents up to three
  steps above it, lead. If these are the country and its regions together, it is national.
- A branch of a party or federation has to name its region.
- The place a party is located in (P131) is often just where its office is. It counts if the
  party has it in its name, and is reported otherwise.
- The country is the fallback for a body that nothing links to a place. It is not used if the
  name has a region in it, or a town in the name of a state enterprise.

## What is written

A body whose QID cadre knows is left alone, and with `--refresh` only its facts are updated.
Its type, territory and label are never touched. The job looks for any other body among those
that came without a QID, with [`pepkit.resolve`](../../../pepkit/README.md#matching-and-typing),
and creates a double if it is unsure.

If a search fails, the others go on, and the job names it and exits with an error at the end.
