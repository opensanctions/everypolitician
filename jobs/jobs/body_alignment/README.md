# Body alignment

Gives the bodies that came into cadre without a type the one that a model is certain of. The
type decides which positions a body can have, so run it before `position_alignment` and
`wd_leaders`.

Run from `jobs/` with the cadre environment described under
[publishing to cadre](../../../pepkit/README.md#publishing-to-cadre), and with
`ANTHROPIC_API_KEY`, or the key for whichever provider `--model` names.

```sh
python -m jobs.body_alignment --output /tmp/eval.csv eval
python -m jobs.body_alignment --output /tmp/types-at.csv align at
python -m jobs.body_alignment --output /tmp/types-at.csv align at --write
```

- `align` asks about each untyped body of a country. It stores an answer of high confidence,
  with the reason in the audit log, and only on a body that is still untyped. The rest stays
  in the report. `--batch` asks at half the price: run it again later to collect the answers.
- `eval` replays [`data/body_gold.csv`](../../../data/body_gold.csv), whose bodies needn't be
  in cadre. An empty type there means that none fits, as for a private company. Run it after
  a change to the prompt or the types.

The model reads what cadre holds on a body, and its classes, legal form, owners with their
shares, and parent organisation on Wikidata. The rules are in
`pepkit/pepkit/resolve/bodies_types.md`. The municipal administrations of France and Spain are
skipped.
