# Office-holders from a zavod crawler

Copies the people, positions and occupancies that one OpenSanctions PEP crawler publishes
into cadre, where they outlast the crawler and can be corrected.

Run from `jobs/` with the cadre environment described under
[publishing to cadre](../../../pepkit/README.md#publishing-to-cadre). It needs no model.

```sh
python -m jobs.zavodftm_import nz_parliament --output /tmp/nz.csv
python -m jobs.zavodftm_import nz_parliament --write --output /tmp/nz.csv
```

The job reads the crawler's last successful run from data.opensanctions.org:
`statements.parquet` for the values, and `entities.ftm.json` for the QIDs that
OpenSanctions has matched to the crawler's IDs.

* Records are in the namespace `zavod`, under the crawler's own entity IDs.
* Facts cite the entity's `sourceUrl`, for a tenure else its holder's, else the dataset's
  page. Their origin is the name of the dataset.
* A QID is enough to join a person cadre already has. It is left off, with the reason in the
  report, if it would merge two people in cadre or give one a second QID. It is also left off
  if OpenSanctions has merged several QIDs into the person, since they may belong to
  namesakes, unless cadre already has one of them under the crawler's ID. People without a
  QID are created, never matched by name.
* A position that cadre has is used and never changed. One that it lacks is created without
  a type if it has a single country, so run `position_alignment` afterwards. Tenures of
  other positions are skipped.
* People who died over 5 years ago or were born over 120 years ago are left out. cadre
  would delete their details.

**Tenures without an end stay open.** The crawler's `current` is not imported, but cadre
takes the holder of an open tenure to be in office. Someone who drops off a roster without
dates, such as `ke_senate`, stays exposed until a person or another source ends the tenure.

The job is not ready for crawlers that only give years, such as `us_congress`. The ID of an
occupancy changes with its dates, and cadre only recognises the new one as the same term if
the start matches to the month. Otherwise the old tenure stays open beside it.

The report has a row per occupancy. `person_action` and `decision` are `create`, `update` or
`skip`. In a dry run they say what would happen. cadre may fold a new tenure into one it has
from another source, and `tenure_id` then names that one.

Compare the dates before importing a country that cadre has from another source. A term that
the two date differently, by election day and by first sitting for example, does not fold and
ends up in cadre twice. Such pairs have to be merged afterwards.
