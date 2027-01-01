# Political party leadership

Imports the leaders and officials of political parties in EU countries. It
needs the cadre environment described under
[publishing to cadre](../../../pepkit/README.md#publishing-to-cadre).

```sh
python -m jobs.wd_party mt --output /tmp/party-preview
python -m jobs.wd_party mt --body Q684886 --write --output /tmp/party-import
```

Pass EU country codes or `--eu27`. Runs preview by default; use `--write` after
inspecting the CSV. With a single country, repeat `--body` to limit a run to
specific eligible QIDs. Separate runs should use distinct output directories.
Omit `--output` to write CSV to stdout.

Positions without a Wikidata item are named by a model, in previews too. This needs
`ANTHROPIC_API_KEY`, or the key for whichever provider `--model` names. Review rows list the
titles that the model supplied itself.

Discovery looks for parties and subclasses of Q7278. It checks current country
and class claims and excludes dissolved parties. A domestic party branch needs a
known local territory. Headquarters and membership of an electoral alliance do
not establish local scope.

The roles are in [`data/roles/party.yml`](../../../data/roles/party.yml). P488,
P3975 and P3320 describe chairs, secretaries-general and board members. P2868
may narrow the role, for example to treasurer. P39 needs a dedicated office or a
recognised role qualified by the party (P108, P2389 or P102). Ordinary membership
and unrelated offices held on a party ticket confer no party office. Chair and
secretary titles alone leave the distinction between leader and subordinate
official open. Their alignment needs review.
