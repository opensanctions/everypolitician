---
description: Reconciliation, the candidate lookup across all resources — the index, the query, the endpoint, and the questions still open.
date: 2026-12-26
tags: [reconcile, lookup, postgres, fts, positions, people, territories, index, search]
---

# Reconcile

Reconciliation answers "do you know X?" for every resource: people, positions, bodies,
position types, body types and territories ("do you know Munich?"). Tenures are not
among them: their identity is structural, decided by their ends and dates
(`tenures.md`). A job describes what it has and gets back a ranked list of
candidates.

It generates candidates. It does not decide. Deciding whether a candidate is the same
thing is a job's work, by rules, a model or a person. That is how the application can
refuse to build an entity resolution pipeline and still prevent duplicates: resolution
is a job that calls reconciliation.

The name is deliberate: nomenklatura has matchers, and the two may or may not
intersect.

## Use cases

1. A position stated in a source. Is there already such an entry? If there are
   candidates, a model decides whether one of them is the same position.
2. A new position. A ranked list of position types, as the input of the alignment job.
3. A person on import. Is this person already in the system? The importing job calls
   reconciliation before it creates anyone, to avoid a duplicate.
4. A search box in the UI, and "resources like this one" on a resource's page, the
   input of a manual merge in dedupe review. The search box is `q` on the lists
   (`api.md`), over the same index.

## Prior art

peploop's reconciliation of office titles against Wikidata positions is the starting
point: Postgres full-text search over folded tokens from labels, aliases and linked
items, a pool of a few hundred rows re-ranked in Python, and a shortlist a model picks
from. There, filtering on country cost a quarter of recall. nomenklatura offers only a
DuckDB blocking index, so there is nothing to reuse directly.

## Rules

Index

- Each resource has an index table of its own, `person_index` to `body_type_index`,
  all ranked by one recipe. A live resource has one row: its words as a weighted
  tsvector, its neighbours as `resource:id` strings, and when it was indexed. All but
  the types also hold their own territory ids, and a person their countries. The row
  goes with its resource, by foreign key.
- The index is a table beside the resource rather than columns on it: a refresh would
  otherwise rewrite the resource's row, and a sweep's batch would hold up writes to it.
- A word stands in a row once, under the strongest weight it has there. The resource's
  own names weigh most, its other names nearly as much, its record keys little, and the
  labels of its neighbours least. Deprecated facts are not indexed, as they are not
  picked.
- Finding a type is a classification, so a type's words are those of its examples: its
  own texts and every name, in every language, of what is aligned to it. This is the
  only way in which types differ. A word is placed as often as examples use it, up to
  twenty times, and a type keeps its 5000 most used words.
- `word` counts how many rows of each resource use each word, and under the empty word
  how many rows there are. The two make a word rare or common, and the words are the
  vocabulary that misspellings are looked up in.
- The neighbours: a person's positions, through its live tenures whatever their
  status; a position's body and type; a body's parent, type and positions; the
  receiving territory of either; a territory's parent. Holders are not a position's
  neighbours: a position may have thousands. A type has none: what is aligned to it enters as examples.
- A person's territories are those of the positions it holds. A position's and a
  body's is its own; a territory's is itself; a type has none.
- A person's row also holds the countries they are of: those their `nationality` and
  `citizenship` facts name, and the countries their offices lie in. The person list's
  territory filter matches them as well as the territories; reconcile does not, so a
  nationality never makes a job's match.
- Text is folded to lower-case ASCII tokens before it reaches Postgres, the same way
  on both sides. Only the scripts rigour transliterates reliably become tokens; a word
  in Han or Arabic script folds to nothing, since its lossy transliteration is
  syllables that match every name. Short tokens of a non-Latin word are dropped as
  transliteration fragments; a Latin word keeps them, for names like Li and initials.
- A search for the doubles of a resource leaves out those marked distinct from it
  (`identity.md`). A search by name does not: the caller still has to tell them apart.
- The index may lag. A write refreshes the row of the resource it writes, inside its
  transaction, and the rows a tenure write or a merge touches; neighbours are left for
  `cadre reprocess`, which refreshes every row that is missing, or older than its
  resource, or older than a neighbour, and then counts the words. A word new since the
  last count is taken for a rare one.

Query

- A query is for one resource type; `cadre/shapes/reconcile.py` says what each field
  means. Every name is folded into words.
- With `any`, the default, words match whole. A row scores the sum of the rarity of the
  words it shares with the query, so that in "Mayor of Laon" it is "Laon" that decides.
  A row's length counts for nothing against it: many names make a resource well
  documented, not vague.
- A word that at most three rows use may be misspelt, or spelt another way: the words
  one edit away from it count half. A word with a digit is a key and stands for itself.
- Without a territory, the rarest words pick the rows to rank, about a thousand, and the
  common ones only rank them; `total` counts the rows ranked.
- With `all`, for a picker that searches as the user types, every word must start one of
  the row's. All rows then match every word, so rarity says nothing: the weights rank
  them, a label that starts as the search does goes first, then the shorter row.
- `territory` is a hard filter, expanded at query time to everything below the given
  territories or along the whole chain, so the scope can be chosen per call. A row
  without territories passes every filter: the types have none, and a person without
  tenures would otherwise be invisible and get duplicated.
- `adjacent` names neighbours; a row that shares one ranks twice as high. `like` builds
  the query from an existing resource's own names and neighbours and leaves it out of
  the answer, for finding its duplicates. Its record keys stay out of that query: they
  are identifiers, and fragments of keys such as `person-<uuid>` match unrelated rows.
- Reconcile is a read: anyone who may read the resource may query it.

Territory use cases the rules rest on

- A position from a state source. The Bavarian Landtag crawler queries positions with
  Bavaria. `below` returns Bavarian and municipal positions; `chain` adds the
  national ones, since a Bundestag seat is a German position.
- A person on import. The Lithuanian SOE crawler queries persons with Lithuania and
  the positions it already reconciled as `adjacent`. A person's territories come from
  those positions.
- A job that does not trust its country data, a Wikidata walk, gives no territory.

## Open

- The adjacency boost is untuned: in the measurements it moved hardly any rank.
- Whether a re-ranking stage in Python, with holder counts and date fit as peploop
  has, is needed once the SQL pool is measured.
- A name written only in a script the fold drops, an Arabic or Chinese name with no
  Latin form, cannot be reconciled. Per-language text configurations, or a
  transliteration for those scripts that does not shatter into syllables.
- Whether short Cyrillic or Greek names, Ли, should keep their short tokens as Latin
  ones do.
- A query in a language none of a resource's names are in, such as a Malay ambassador,
  shares no word but the place's. Translation, or an index of embeddings, would be a
  different recipe.
- The sweep's cost at scale: finding stale persons runs correlated subqueries over
  every person. A watermark design, reindexing the holders of positions changed since
  the last run, is the next step if it shows.
- The sweep misses a neighbour that moves away: a position re-aligned or moved to
  another body leaves its label on the old type's or body's row until that row is
  refreshed for another reason.
- Whether deprecated names should stay searchable: a name a source got wrong is still
  a name a source might send again.
- Holders as a position's neighbours, for queries that know who holds the position.
- The dedupe review screen in the UI, which `like` serves.
