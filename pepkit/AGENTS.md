# pepkit

The library the jobs are built from. Its scope covers several domains: talking to
cadre through cadet (reads, publishing, reports), Wikidata and SPARQL research, and
managing LLM calls, plus cross-cutting pieces such as the cache, HTTP requests and
locating reference data. The module layout follows the code and is reshaped as it
grows.

## A library, not a framework

- Only `pepkit.__main__` parses argv for read-only cadre inspection. Library modules
  never own the run loop. Each job writes its own `main()`.
- Callers create the clients (cache, Wikidata, SPARQL, cadet, LLM) and pass them in.
  There are no hidden globals, and pepkit reads no configuration beyond the env vars
  documented in the README.
- Job-specific vocabularies and decisions come in as arguments. pepkit doesn't hold
  them.

## What goes in

- Code moves into pepkit when a second job needs it, as part of that change.
- Put it where a reader would look for it, and rename or split modules in the same
  change if that is what makes the API read well.

## Curated API

- Each module keeps a small, documented public surface. Helpers are `_private`.
- The README gives each module a line on when to reach for it.

## Rebalancing

- When a module mixes concerns, or its name no longer fits what it holds, rebalance
  in a separate commit before adding to it.
- Rebalancing keeps every behaviour and moves the tests along with the code.
