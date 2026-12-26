# Person research

Imports one person from Wikidata, and optionally their offices. It needs the
cadre environment described under
[publishing to cadre](../../../pepkit/README.md#publishing-to-cadre).

```sh
python -m jobs.wd_person Q115671639 --positions --dry-run --output /tmp/person-preview
```

Omit `--dry-run` to write the person and their positions. The optional
`--positions` flag includes reverse searches for body seats and officeholder
statements. To expand implicit roles the job requires a classified body in cadre
and a role vocabulary for its type in [`data/roles/`](../../../data/roles/).
Other bodies and other holders go to the follow-up report. Standalone offices
retain the territory checks used by the P39 importer. Without `--positions` the
job writes biographies only. The research reports go directly to the output
directory.
