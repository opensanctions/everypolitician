# German federal holdings and Wikidata

[beteiligungskatalog_2024.csv](../../../data/de/beteiligungskatalog_2024.csv) is a curated register of 711 organisations
named in two Federal Ministry of Finance publications. It includes minority
stakes, foreign subsidiaries, former holdings and historical bodies. Inclusion
alone does not establish current federal control.

## Wikidata pilot

On 17 December 2026 we confirmed 27 distinct QIDs in a sample of 60.
Weighting each group's match rate by its size gives **31.8%**, or roughly
**226 entities** across the register. This estimates what the search method
could recover. The estimate is sensitive to small samples, particularly the
ten Uniper companies. The 33 unresolved searches leave QID existence open.
The other 651 entities remain unchecked.

| Group | Register | Sample | Confirmed | Review | Unresolved |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct holdings | 125 | 15 | 7 | 0 | 8 |
| Deutsche Bahn | 142 | 10 | 7 | 0 | 3 |
| Uniper | 158 | 10 | 0 | 0 | 10 |
| Other companies | 272 | 15 | 3 | 0 | 12 |
| Federal bodies | 14 | 10 | 10 | 0 | 0 |

Federal bodies take precedence over direct holdings, then the 2025 group
determines the remaining strata. Report-only subsidiaries fall under other.
Within each stratum we selected the lowest SHA-256 hashes of `bmf-2:` plus
the local ID. We chose the seed to include a documented rename before looking
up QIDs. This was an exploratory pilot.

The preferred name alone retrieved 15 of the confirmed items. Aliases and
shorter forms found another 12. For example, Germany Trade and Invest
matched without the longer legal description. Both SWEG Bahn Stuttgart and
DB Regio Stuttgart returned the same item. Schenker Logistics in Spain
returned the German group company, which we rejected.

A wider search looks worthwhile, especially for direct holdings and rail
operators. Retain the manual check for parent companies, brands, branches,
similarly named firms and archives. For small foreign subsidiaries, try
local-language names and registration numbers before assuming absence.

## Reproduce the search

From `jobs/` with the jobs dependencies installed, run the summary offline
or request fresh candidate output using the shared pepkit cache.

```sh
python -m jobs.de_soe.reconcile --summary
PEPKIT_DATABASE_URL=postgresql+psycopg:///pepkit python -m jobs.de_soe.reconcile > /tmp/de-soe-pilot.jsonl
```

The search uses the [Wikidata API](https://www.wikidata.org/w/api.php)
in German and English, taking up to five results per language and search
term. It tries the name, aliases and variants without legal forms or trailing
qualifiers. Each JSON line records one sampled entity, search terms and
candidate items with their revisions, matching queries and selected claims.
Requests share pepkit's pacing and seven-day cache. If a request fails, rerun
the command. A partial output file is an incomplete search. Neither command
edits the register or writes to cadre.

Review each item against the organisation's name, jurisdiction, headquarters,
business, parent, website and name history. Use `matched` with a canonical
`qid` and revision link in `match_evidence` when corroborated. Use `review`
and `candidate_qids` for plausible but uncertain identities, `unresolved` for
a completed search without a plausible candidate, and `unchecked` otherwise.
The current CSV records the decisions. Live results can change.

## Sources and consolidation

We extracted the tables by PDF column position, joined wrapped lines, checked
the numbered entries and preserved the printed PDF file page index starting
at one. The three source codes in `sources` refer to the following extracts.

- A25 covers all 476 company rows on pages 3–17 of the
  [2025 affiliation list](https://www.bundesfinanzministerium.de/Content/DE/Standardartikel/Themen/Bundesvermoegen/Privatisierungs_und_Beteiligungspolitik/Beteiligungspolitik/Beteiligungsberichte/liste-mit-bund-verbundene-unternehmen-download.pdf?__blob=publicationFile&v=7)
  dated 31 December 2025. ZenDiS appears twice on page 13.
- F25 covers the 14 federal bodies on page 18 of that list. We split two
  Bundesinstitut names printed together and corrected the I in Paul-Ehrlich-Institut.
- B24 covers 469 shareholder rows from the
  [2025 holdings report](https://www.bundesfinanzministerium.de/Content/DE/Downloads/Broschueren_Bestellservice/beteiligungsbericht-des-bundes-2025.pdf?__blob=publicationFile&v=5)
  for 2024. Pages 35–38 and 44–48 contain 127 direct rows. Pages 394–428
  contain 342 rows for 320 numbered indirect companies. Sections 6.2 and 6.3
  repeat section 6.1 and were skipped.

For example, `B24:p47:6.7/8:r106` means PDF page 47, section 6.7, entry
8, extracted row 106. Row numbers start at one within each extract, counting
each shareholder separately. The stable local ID uses the first A, F or B
row associated with the entity. Keep IDs fixed when adding sources.

We matched full names, checked punctuation and abbreviation variants and
reviewed renames against seats, shareholders and source notes. Examples include
[Euro Cargo Rail becoming DB Cargo France](https://fr.dbcargo.com/rail-fr-fr/entreprise/histoire)
and [DB Netz becoming DB InfraGO](https://www.bundesfinanzministerium.de/Content/DE/Downloads/Broschueren_Bestellservice/beteiligungsbericht-des-bundes-2024.pdf?__blob=publicationFile&v=10#page=245).
DB Station&Service was a separate merging entity. The truncated Bulgarian
entry on page 13 was linked to WIEE Bulgaria using Sofia, liquidation status
and the [holding company's report](https://www.lobbyregister.bundestag.de/media/d4/59/748991/SEEHG_Geschaeftsbericht_2025.pdf#page=57).

The CSV uses UTF-8 and pipes within multivalued fields. We prefer the newer
name and seat, preserving alternative names and useful search aliases.
Country codes use ISO alpha-2. Missing seats remain blank, including 54
companies without a country in the selected tables. The direct and indirect
flags indicate presence in the respective 2024 tables. Zero means no entry
there. Shareholders are the distinct names printed in those tables.
