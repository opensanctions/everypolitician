# Running jobs in a session

How we tend to work, not a rulebook.

- cadre isn't the output of one reproducible pipeline. It holds what jobs bring in, plus the
  fixes people and agents make in between.
- The job does what can be programmed. The agent checks the result against the sources and
  helps to fix what is wrong.

## From territories to people

- Territories come first, then bodies, which are optional. Together they define positions,
  and positions lead to people.
- Each step adds context and evidence. Without it, there is no telling whether a person is
  politically exposed.

## Jobs supply data, cadre decides exposure

- Bring in as much as the source has, positions especially. The exposure rules are still
  changing.
- Following cadre's decisions is good: `wd_holders` reads the positions that are typed and in
  scope, so once a position gets a type, its holders start flowing.
- Avoid making those decisions in the job, such as a list of position types that matter. A
  new policy in cadre would then change nothing.

## Fix the job or fix the data

- Improve the job if it misreads good data, or if a simple rule catches an error that keeps
  turning up.
- If a few items are wrong in Wikidata, let the job run and fix them in cadre: merge, split,
  correct a value, change a type. That is normal work.
- Go through the fixes with the user as a batch, and give each an audit note.

## Rather a double than a wrong merge

- Doubles are easy for us and our customers to spot. Two people merged into one are not.
- So keep things slightly undermerged: if in doubt, leave two and report them.

## What survives the next run

- Merges, splits and distinct marks do. So do types, territories and bodies, with most jobs.
- A retired fact comes back if the source still has it. Mark the value `deprecated` instead,
  from another account than the job's. That keeps it out of the export, but the job can still
  bring it back into a column, such as a tenure's end date.
- A deleted resource comes back if the job still finds it.
- After a re-run, check that earlier fixes still hold.

## Country sweeps

For when a customer asks about a country, or we find a hole in its coverage. A rough
playbook: adapt it to the country, and update it when a job is added.

1. **Take stock:** what cadre holds, what is missing, which jobs cover the country.
2. **Territories:** `wd_territories`, if subdivisions are missing.
3. **Bodies:** `wd_bodies`, then `body_alignment` for their types. Later steps build on both.
4. **Positions:** `wd_positions`. Run `wd_municipal` first if Wikidata has an item for nearly
   every mayor.
5. **Types:** `body_alignment` again for the bodies that came with the positions, then
   `position_alignment`, so that `wd_holders` has positions to follow.
6. **Holders:** `wd_holders`, and `wd_leaders` for state-owned enterprises, parties and
   sports bodies.
7. **Wikipedia:** `wikipedia_extract`, with its `place` and `publish`.
8. **Zavod crawlers:** `zavodftm_import` for each that covers the country. Compare dates
   first, as terms dated differently end up twice.
9. **Types again**, for bodies and positions added since.
10. **Clean up** across all sources: doubles, terms that never ended, contradictory dates,
    wrong types, important positions without a holder.
