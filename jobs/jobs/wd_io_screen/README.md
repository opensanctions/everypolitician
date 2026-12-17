# International organisation screen

Screens the full register of international organisations without writing to
cadre, to find candidates for [`wd_io`](../wd_io/README.md).

```sh
python -m jobs.wd_io_screen --output /tmp/io-screen
```

The register in [`data/intl_orgs.csv`](../../../data/intl_orgs.csv) holds the 197
gov.igo entries from zavod's international organisation list. The screen records
candidate bodies, office links and people with qualifying statement patterns. It
includes weak links such as representatives *to* a body. Verify the actual
institution, title and holder before approving a role. Supply
`--zavod-statements /path/to/statements.pack` for a comparison against a local
wd_soe snapshot using its organisation and role IDs.
