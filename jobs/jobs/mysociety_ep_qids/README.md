# EveryPolitician QIDs

> **Do not rerun this against production.** The QIDs are loaded, and the job refuses to
> run there.

Attaches the QIDs in `mysociety-ep-qids.csv`, which OpenSanctions resolved for
EveryPolitician's persons, to the persons [`mysociety_ep`](../mysociety_ep/README.md)
wrote. Run it after that job.

Some of these QIDs are wrong and were corrected by hand in the production database only.
The CSV still has them, so a rerun would attach them again and could merge different
people, who then have to be split one by one.

```sh
CADRE_API_URL=https://api.test.everypolitician.org python -m jobs.mysociety_ep_qids
```

`CADRE_API_TOKEN` is the secret of an account with the `data-editor` role. Without
`CADRE_API_URL` the job would write to production, so it stops.
