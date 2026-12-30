# Jobs

Each job is a small program that researches one source and writes what it finds into
cadre through cadet. Jobs are built from pepkit.

## Layout

- A job is a directory in the `jobs` package, `jobs/jobs/<name>/` from the repo root,
  run as `python -m jobs.<name>`. It holds its script or scripts, a README, a
  `data/` directory for inputs only it reads, and its tests. Deleting the directory
  removes the job completely.
- Reference data that is shared, curated or combined goes in `data/` at the repo root,
  as the root `AGENTS.md` describes.

## Independence

- A job never imports from another job.
- When a second job needs a function, move it into pepkit as part of that change. Don't
  copy it between jobs.
- Vocabularies and choices that belong to one job stay in that job and are passed to
  pepkit as arguments.
- A rule that keeps the data coherent belongs in cadre, not in a job.

## Command line

- Keep it small: a positional scope, `--write`, `--output`, and settings from env vars
  documented in the README.
- Add a flag or subcommand only for a need that has actually come up. A job that keeps
  gaining options is probably two jobs.
- A human review loop prints its candidates and takes verdicts as subcommands. It is
  not an interactive interface.
