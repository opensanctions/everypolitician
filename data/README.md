# Reference data

Data that several jobs read, or that outlives any one job. A job's own inputs stay in
its directory. Code finds this directory through `pepkit.refdata`, which reads
`PEPKIT_REFDATA_PATH` and defaults to this directory.

Each entry is either curated by hand or written by one job, never both.

| Path | Maintained by | Content |
| --- | --- | --- |
| `types.yml` | hand | Body and position types, loaded into cadre by `regime_data`. |
| `regimes/` | hand | One file per PEP regime with its rules, loaded by `regime_data`. |
| `roles/` | hand | Reviewed leadership roles per body type and the position types they align to; loaded by `pepkit.wikidata.positions.vocabulary`. |
| `position_gold.csv` | hand | A random sample of Wikidata positions with the type each should have, to measure reconcile against. Never used as seeds. `reviewed` is blank until a person has checked the type. |
| `body_gold.csv` | hand | Bodies with the type each should have, to measure `body_alignment` against. `reviewed` is blank until a person has checked the type. |
| `body_seeds.csv` | hand | Wikidata bodies of a known type, more for types whose names vary most, such as `agency`; loaded by `position_alignment seed` as examples for reconcile. |
| `position_seeds.csv` | hand | Wikidata positions of a known type, about six per position type; `position_alignment seed` aligns them so reconcile has examples. |
| `generic_positions.csv` | hand | Wikidata titles such as "mayor" that name no single office. |
| `intl_orgs.csv` | hand | The 197 international organisations (gov.igo) from zavod's register, with their scope. |
| `terms.csv` | `wd_terms` | Legislative terms from Wikidata, loaded by `wd_terms.load`. |
| `de/beteiligungskatalog_2024.csv` | hand | The 711 organisations in the Federal Ministry of Finance's holdings publications, with their stakes, sources and Wikidata match verdicts; read by `de_soe`. |
| `cn/` | hand | Leading office-holders in China, one row per person and per tenure, with sources and external IDs. Columns and identity rules are in `cn/README.md`. |
| `ng/` | hand | Office-holders in Nigeria at federal, state and local level, with territories, constituencies, positions, dated tenures and sources. Columns and identity rules are in `ng/README.md`. |
