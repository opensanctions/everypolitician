# Fixing data

## Fix the job or fix the data

- Improve the job if it misreads good data, or if a simple rule catches an error that keeps
  turning up.
- If a few items are wrong in Wikidata, let the job run and fix them in cadre: merge, split,
  correct a value, change a type. That is normal work. Read `merging.md` before a merge.
- Go through the fixes with the user as a batch, and give each an audit note.

## What survives the next run

- Merges, splits and distinct marks do. So do types, territories and bodies, with most jobs.
- A retired fact comes back if the source still has it. Mark the value `deprecated` instead,
  from another account than the job's and on the record that holds it. That keeps it out of
  the export and the columns, even if the job sends it again.
- To end a tenure, write an `endDate` fact with its source, from another account than the
  job's. If nobody knows the date, write a `status` fact that says `ended`. Setting only the
  `status` field does not last: the next run may send `current` again.
- A deleted resource comes back if the job still finds it.
- After a re-run, check that earlier fixes still hold.
