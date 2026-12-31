# EveryPolitician import

> **Do not rerun this against production.** The import is done, and the job refuses to
> run there.

Loads mySociety's EveryPolitician data, frozen in 2019, into cadre: legislatures, their
members and the terms they sat.

Some of the source's QIDs belong to someone else, often a namesake. They joined
different people into one, and were corrected by hand in the production database only.
The source still has them, so a rerun would attach them again and merge the separated
people. A merge is only taken apart by splitting each person. The same goes for
[`mysociety_ep_qids`](../mysociety_ep_qids/README.md).

Any other cadre can be loaded, and gets the wrong QIDs too:

```sh
CADRE_API_URL=https://api.test.everypolitician.org python -m jobs.mysociety_ep
CADRE_API_URL=https://api.test.everypolitician.org python -m jobs.mysociety_ep DE AD
```

`CADRE_API_TOKEN` is the secret of an account with the `data-editor` role. Without
`CADRE_API_URL` the job would write to production, so it stops.
