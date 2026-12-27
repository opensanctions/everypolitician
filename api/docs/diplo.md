---
description: Embassies and diplomats — territory is the sending state, receiving territory the state or organisation they are accredited to, on bodies and positions alike.
date: 2026-12-27
tags: [diplomats, embassies, territory, position, body, accreditation, wikidata]
---

# Diplomatic posts

An embassy or an ambassador always stands between two territories: the state that sends
and the state or organisation that receives. Everything else in the model has one.
With a single unlabelled field, sources and jobs fill in either, and the US ambassador
to Spain becomes a Spanish official.

## Rules

- **`territory` is the sending state**, on the body and on the position. It is the
  territory that entrusts the function, as for any other position. The mission is an
  institution of the sender, and the diplomat its official.
- **`receiving_territory` is who they are accredited to**: a state, or an organisation
  that is a territory here, such as the European Union or the United Nations. It means
  the same on bodies and positions, and is null on everything that is not diplomatic.
- **It is not the location.** France has two embassies in Rome, one to Italy and one to
  the Holy See. Sender and city are the same; only the receiving territory tells them
  apart. Where a mission physically sits is not recorded.
- **One accreditation, one position.** Ambassador to Spain and ambassador to Andorra are
  two positions, even when one person always holds both. Each has its own holders and
  dates. A source's combined post is never filed under one of its states alone.
- **A mission has one receiving territory, the main one.** The others follow from the
  positions in it.
- **A position never takes it from its body**, because the two can differ. An empty one
  stays empty: a gap is better than a wrong accreditation.
- **Only `territory` has consequences.** The derived `country` and
  `subnationalArea`, exposure (domestic or foreign), the historical status and the
  territory filters all follow the sender. The receiving territory's label makes the row
  findable in reconcile, and no more: a query scoped to Spain does not return the
  ambassadors sent there.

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

- `P17` (country) on an ambassador item is mostly the receiver, sometimes the sender.
  `P137` (operator) named the sender until it was removed from thousands of ambassador
  items in October 2026, without consensus.
- An **ambassador**'s two sides come from the classes of its item: "ambassador of X" is
  an instance of Q29918328, "ambassador to Y" of Q29918335. Without them, as for most
  consuls, both come from the mission the item directs.
- A **mission**'s sender is its `P137`, or the country of the ministry named there. Its
  receiver is the one its ambassador has, else `P17`, the host. For a mission to an
  organisation `P17` is only the city's country, so without an ambassador it stays empty.
- A diplomat whose sender is unknown or contradictory is not imported, nor is a post
  that covers several states.
- `P1001` (jurisdiction) lists every accreditation of an embassy, or a consulate's
  district, and does not say which is the main one.

## Open

- Most diplomatic posts imported before this rule are filed under the receiver. They have
  to be moved, since imports set a territory only on create.
- Organisations that are not territories, such as NATO or UNESCO: whether they become
  territories, or the receiving territory stays empty and the name says it.
- Senders and receivers that no longer exist, such as East Germany or the Soviet Union,
  where Wikidata's classes name no territory cadre knows.
- Whether a consulate's receiving territory is the host country or its consular district.
- Whether lists should filter by receiving territory, for "all ambassadors to Spain".
