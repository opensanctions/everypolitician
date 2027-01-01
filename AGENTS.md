# EveryPolitician

A database of political office-holders. This is a monorepo:

- `api/`: cadre, the API that owns the data (Python, FastAPI, Postgres). Rules for
  working in it are in `api/AGENTS.md`.
- `site/`: everypolitician.org, public pages and `/admin` (Next.js). Rules in
  `site/AGENTS.md`.
- `cadet/`: the Python client for cadre's API.
- `jobs/`: the programs that write data into cadre. Rules in `jobs/AGENTS.md`.
- `pepkit/`: the library the jobs are built from. Rules in `pepkit/AGENTS.md`.
- `data/`: reference data that outlives any one job.
- `docs/`: how we work across the projects, one concept or practice per file.
  `docs/AGENTS.md` says what each file covers: check it before running jobs or fixing data.

## Boundaries

- cadre owns the data and its integrity rules. The site and the jobs are clients of its
  HTTP API and never read or write its database.
- Jobs reach the API through cadet. A rule that keeps the data coherent belongs in
  cadre, not in a job.
- A job never imports from another job. Code that two jobs need lives in pepkit.

## Reference data

- `data/` at the repo root holds external research, manual fixes and overrides, review
  verdicts, and files that several jobs write or combine. A job's own `data/` holds
  only inputs that job alone reads.
- Each file or directory in `data/` is either hand-curated or written by one named job,
  never both; `data/README.md` says which. When people correct generated output, the
  corrections go in a separate overrides file.
- Code finds `data/` through pepkit, which reads `PEPKIT_REFDATA_PATH` and defaults to
  the repo's `data/`. No code builds that path itself.

## Documents

- cadre's design documents are in `api/docs/`, written to the conventions in
  `api/AGENTS.md`.
- `plans/` is local and gitignored: transitional context for a change in progress. No
  code, doc, commit message or PR refers to it.

## Checks

Each project has its own gate: `make check` in `api/` (cadre, then cadet), `pepkit/`
and `jobs/`; `npm run check-styles` and `npm run test:run` in `site/`.
