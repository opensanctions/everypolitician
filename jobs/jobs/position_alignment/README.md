# position_alignment

Gives positions without a type a position type, whatever source they came from. For
each position, cadre's position-type reconcile ranks the candidate types from its names,
and a model picks one candidate or none. Exposure and export topics are derived from the
type, so an unaligned position is not screened under any rule.

Two things decide the quality of an alignment, and the job measures each one separately:

- **reconcile**: whether the right type is among the top K candidates, and at what rank.
- **the prompt** (`prompt.md`): whether the model picks the right candidate, or picks none
  when none fits.

## Environment

- `CADRE_API_URL`, `CADRE_API_TOKEN`: the cadre server and a job account. It needs
  `data-viewer` to read, and also `data-editor` for `align --write`.
- `ANTHROPIC_API_KEY`, or the key for whichever provider `--model` names.

```sh
export CADRE_API_URL=https://api.test.everypolitician.org
export CADRE_API_TOKEN=$CADRE_TEST_API_BASE_SECRET
```

## Modes

```sh
python -m jobs.position_alignment seed --write            # align the seed positions and bodies
python -m jobs.position_alignment train --limit 20        # print picks, write nothing
python -m jobs.position_alignment label src:key government.head  # record a verdict
python -m jobs.position_alignment label src:key none      # no candidate type fits
python -m jobs.position_alignment eval                    # replay the verdicts
python -m jobs.position_alignment align --limit 100       # dry run, CSV report
python -m jobs.position_alignment align --territory lt    # one country, all levels
python -m jobs.position_alignment align --write           # write high-confidence picks
```

- `seed` aligns the positions in `data/position_seeds.csv` and the bodies in
  `data/body_seeds.csv`, about half a dozen per type, so that reconcile has examples
  of the types before anything else is aligned. It leaves a type a position or body
  already has, and reports those cadre does not hold: run it again after an import.
  Run `cadre reprocess` afterwards.
- `train` prints each unaligned position that has no verdict yet: its context, the
  ranked candidates with their scores, and the model's pick. Each block ends with the
  `label` command that would accept the pick.
- `label` saves a snapshot of the position's context together with the verdict to
  `data/gold.jsonl`. If a position is labelled twice, the later verdict wins.
- `eval` reconciles each saved snapshot again against the current index, and asks the
  current prompt and model again. It reports reconcile recall@1, @5 and @K, the
  model's accuracy on the positions whose type reconcile found, and how often it
  abstains on the no-fit verdicts. It also counts the verdicts whose positions are
  already aligned in cadre: their labels are in the type index, which inflates recall.
- `--territory`, for `train` and `align`, takes a territory id or rigour code and covers
  its active subdivisions too.
- `align` writes only high-confidence picks, and only to positions that still have no
  type. The model, the prompt version and the reason are stored as the write's audit
  note. Reports go to `data/reports/`, with rows in the order the picks arrive.

The model is asked about all positions of a run in parallel, after their contexts are
read. Its answers are kept in [pepkit's cache](../../../pepkit/README.md#models), so a
repeated run only pays for positions whose context, candidates or prompt changed. A
position the model fails on is reported and asked again by the next run.

`align --batch` asks through the provider's batch API, at half the price. Its report shows
the positions as `waiting`. Run the same command again, usually within the hour, to collect
the picks. It asks anew about a position whose context or candidates changed meanwhile.

`--model` takes a pydantic_ai model name and defaults to `anthropic:claude-sonnet-5-5`.
`--candidates` sets K, the number of candidates, and defaults to 10.

An aligned position's label reaches its type's reconcile row only when
`cadre reprocess` runs, so run it between `align` batches for later positions to
benefit.

## Known limits

- Reconcile is the weak axis. Its scores are not normalised across types, so `soe.*` and
  `legislature.member` fill most candidate lists, and types such as `government.head`,
  `head_of_state`, `government.deputy_head` or `diplomatic_mission.head` are often
  missing. The model then answers none, which is right for the candidates it got. This
  affects positions without a body, or whose body has no type. A prior from the
  territory's level is the next thing to try.
- A position in a body whose type is known is offered every type of that body type, whatever
  the search found.
- Every shortlist includes `not_a_position`, `honour`, `unclassified` and
  `other_position`. The last is for a known function outside the codebook.
  The model sees the remaining codes for reference so it can abstain if a
  specific type is missing from the shortlist.
- A label like "Director, X" does not say whether the office is the head or a senior
  executive, so its picks stay below high confidence. The fix belongs in the job that
  makes the label.
- Only positions are aligned. Bodies without a type, such as those `wd_positions`
  creates, stay untyped.
