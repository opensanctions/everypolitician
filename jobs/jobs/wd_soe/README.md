# Wikidata state-owned enterprises

Run from `jobs/` with `CADRE_API_URL` set to the intended cadre server and
`CADRE_API_TOKEN` set to a job account secret. The account needs `data-viewer`
for previews and also `data-editor` for publication. The server needs the
territories and SOE types from `territory_base` and `regime_data`.

```sh
export PEPKIT_DATABASE_URL=postgresql+psycopg:///pepkit
python -m jobs.wd_soe de --body Q658270 --output /tmp/kfw
python -m jobs.wd_soe de mt --output /tmp/soe-preview
python -m jobs.wd_soe de mt --write --output /tmp/soe-import
python -m jobs.wd_soe --eu27 --output /tmp/soe-eu
```

The cache defaults to the local PostgreSQL database `pepkit`. Runs preview by
default: they fill the cache and read existing cadre records. Use `--write` to write
through cadet, and `--refresh` to bypass the source cache. Cadre lookups are
always live. Repeat `--body` within one country to check selected typed
enterprises. Focused runs skip the ownership-only review queue.

Positions without a Wikidata item are named by a model, in previews too. This needs
`ANTHROPIC_API_KEY`, or the key for whichever provider `--model` names. Review rows list the
titles that the model supplied itself.

## What gets published

* The job indexes P31 and P1454 statements for state-owned enterprises and
  municipal companies, including subclasses, by country. It checks each
  item's current claims and excludes dissolved enterprises and historical
  forms. A qualifying body can have no known officeholders.
* The job follows P127 and P749 for up to three steps to identify a controlling
  territory. An unresolved local or conflicting jurisdiction needs review.
  If the country and its regions are direct joint owners, the country is
  their common jurisdiction. A `jurisdiction` row records the owners. This
  says nothing about majority ownership. A contrary jurisdiction, local
  enterprise type or unresolved owner requires review. When there is no
  evidence of a controlling territory the enterprise country is the fallback.
* P169, P1037, P488, P5052 and P3320 statements and their P2868 qualifiers
  describe company-side appointments. On people the job reads P39 scoped
  by P108 or P2389 and follows dedicated office items linked by P2389 or
  P2388. Dedicated offices can also name their holders through P1308.
  Role-qualified employment and membership statements can add terms.
  It keeps past and present non-deprecated terms and their citations.
* Each QID uses `wikidata`. A generated position groups one enterprise's
  statements for the same role using their GUIDs as records. The namespaces
  are `wikidata-soe-seat` for enterprise statements and `wikidata-p39` for
  P39 statements, shared with `wd_holders`. Officeholder claims use
  `wikidata-p1308` and role-qualified ties use `wikidata-org-role`. The same GUID identifies a
  tenure on the tenure resource. Cadre may fold overlapping evidence into
  a single tenure. A dedicated office's QID takes precedence.
* The body is aligned to `soe`. Clear roles receive position types. Ambiguous
  director and president titles stay unaligned for review. Unknown qualifiers
  and conflicting identities go to review. Disappearing claims are flagged
  when their source is revisited and are left intact.

## Reading the reports

The CSV goes to stdout or one file per country in `--output`. A published row
includes the cadre ID returned by the API. Count distinct tenure IDs to count
stored terms. Review rows include evidence and a reason. The ownership-only
queue comes from the Wikidata dump on QLever. It contains broad, unverified
links to public actors and can include non-enterprises. These paths alone
never qualify an enterprise for publication.

Jobs sharing the cache share request budgets and server cooldowns. If QLever
is unavailable, the job still processes explicitly typed bodies, writes an
`incomplete` row and exits nonzero after the requested countries. A failure
of primary Wikidata or cadre requests stops the run. Rerun affected countries
after the cooldown. If only the review queue failed, run
`python -m jobs.wd_soe at --ownership-report --output /tmp/soe-ownership`
to generate that queue separately without writing to cadre. In this mode a
long QLever cooldown allows a fallback to the live Wikidata query service.
Completed writes are keyed by source records and can be
replayed. Use a new output directory to keep the previous reports.
