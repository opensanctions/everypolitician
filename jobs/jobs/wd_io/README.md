# International organisation leadership

Imports the heads and officials of the reviewed international organisations. It
needs the cadre environment described under
[publishing to cadre](../../../pepkit/README.md#publishing-to-cadre).

```sh
python -m jobs.wd_io --all --output /tmp/io-preview
python -m jobs.wd_io un --body Q7817 --write --output /tmp/io-import
```

Pass one or more of `eu`, `un`, `zz` or use `--all`. Runs preview by default;
use `--write` after inspecting the CSV. With a single scope, repeat `--body` to
limit a run to specific organisations.

Positions without a Wikidata item are named by a model, in previews too. This needs
`ANTHROPIC_API_KEY`, or the key for whichever provider `--model` names. Review rows list the
titles that the model supplied itself.

The reviewed organisations and their roles are in
[`data/roles/io.yml`](../../../data/roles/io.yml), a subset of the register in
[`data/intl_orgs.csv`](../../../data/intl_orgs.csv). To add one, check the
institution, its scope, head property, office QID and generic titles on
Wikidata. Specify any additional organs directed by the same office explicitly.
The job checks the direction links at import time. P17 often names a host
country and never selects an organisation's territory. The Commission has a
president and a separate secretary-general. At the UN the secretary-general
heads the organisation.
