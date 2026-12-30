---
description: Embassies and diplomats — territory is the sending state, receiving territory the state or organisation they are accredited to, on bodies and positions alike.
date: 2026-12-27
tags: [diplomats, embassies, territory, position, body, accreditation, wikidata]
---

# Diplomatic posts

An embassy or an ambassador stands between two territories: the state that sends and the
state or organisation that receives. Everything else in the model has one. With a single
unlabelled field, writers fill in either, and the US ambassador to Spain becomes a
Spanish official.

## Rules

- **`territory` is the sending state**, on the body and on the position. It entrusts the
  function, as for any other position: the mission is an institution of the sender, and
  the diplomat its official.
- **`receiving_territory` is who they are accredited to**: a state, or an organisation
  that is a territory here, such as the European Union or the United Nations. It is null
  on everything that is not diplomatic.
- **It is not the location.** France has two embassies in Rome, one to Italy and one to
  the Holy See, and only the receiving territory tells them apart. Where a mission
  physically sits is not recorded.
- **One accreditation, one position.** Ambassador to Spain and ambassador to Andorra are
  two positions, even when one person always holds both: each has its own holders and
  dates. A source's combined post is never filed under one of its states alone.
- **A mission has one receiving territory, the main one.** The others follow from the
  positions in it.
- **A position never takes it from its body**, because the two can differ. An empty one
  stays empty: a gap is better than a wrong accreditation.
- **Only `territory` has consequences.** The derived `country` and `subnationalArea`,
  exposure, the historical status and the territory filters all follow the sender. The
  receiving territory only makes the row findable by its label in reconcile: a query
  scoped to Spain does not return the ambassadors sent there.

| | `territory` | `receiving_territory` |
|---|---|---|
| Embassy of France in Italy | France | Italy |
| Embassy of France to the Holy See, in Rome | France | Holy See |
| Permanent Representation of Malta to the EU, in Brussels | Malta | European Union |
| Embassy of Denmark in Moscow | Denmark | Russia |
| Ambassador of Denmark to Russia, in that embassy | Denmark | Russia |
| Ambassador of Denmark to Belarus, in that embassy | Denmark | Belarus |

## Reading Wikidata

Wikidata has no settled way to name the sender, so no single property can be trusted:

- **An ambassador's `P17` (country) is not used.** It is mostly the receiver, sometimes
  the sender. `P137` (operator) named the sender until it was removed from thousands of
  ambassador items in October 2026, without consensus.
- **An ambassador's two sides come from the classes of the item**: "ambassador of X" is
  an instance of Q29918328, "ambassador to Y" of Q29918335. What they leave out, as for
  most consuls, comes from the mission the item directs.
- **A mission's sender is its `P137`**, or the country of the ministry named there.
- **A mission's receiver is the one its ambassador has**, else the host in `P17`. For a
  mission to an organisation the host is only the city's country, so without an
  ambassador it stays empty. `P1001` (jurisdiction) lists every accreditation of an
  embassy, or a consulate's district, without saying which is the main one.
- **Without a certain sender a diplomat is not imported**, nor is a post that covers
  several states.
- **An import sets both territories only on create**, so corrections made here stay.

## Open

Gaps in the import:

- Posts to and from states that no longer exist, such as the Soviet Union. Wikidata
  keeps them in classes of their own, Q30064737 and Q30082664, which are not read yet, so
  the receiver stays empty and a sender goes missing.
- Posts to the EU and the UN. Their classes name no territory, so the receiver stays
  empty.

Questions about the model:

- Organisations that are not territories, such as NATO or UNESCO: whether they become
  territories, or the receiving territory stays empty and the name says it.
- Whether a consulate's receiving territory is the host country or its consular district.
- Whether lists should filter by receiving territory, for "all ambassadors to Spain".
