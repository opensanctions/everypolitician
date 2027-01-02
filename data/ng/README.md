# Nigerian office-holders

People who hold or held public positions in Nigeria, with the country's subnational structure
and a source for every row. All files are maintained by hand.

| File | Content |
| --- | --- |
| `territories.csv` | The states, the Federal Capital Territory, the local government areas and area councils, and the development areas some states have created below them. |
| `constituencies.csv` | Senatorial districts, federal constituencies and state constituencies, each with its state. |
| `bodies.csv` | Ministries, assemblies, courts, agencies, state-owned enterprises, commands and councils. |
| `positions.csv` | One row per position. |
| `people.csv` | One row per person. |
| `tenures.csv` | One row per person, position and term, or per unbroken time in a position without terms. |
| `facts.csv` | Single facts about a person, each with its source: birth dates on which sources disagree or that were found apart from a tenure, and ages given by election candidates. |
| `sources.csv` | Every source, with its URL. The licence is named for datasets under an open one. |
| `distinct.csv` | Pairs of people or places that look alike and are known to be two. |
| `unresolved.csv` | Contradictions and gaps for a person to decide. |

## Scope

`tier` in `positions.csv` says how thoroughly a position was researched.

Tier 1 has the president and ministers, the National Assembly, governors and their deputies,
state assemblies, state commissioners, judges of the superior courts, permanent secretaries,
heads of mission, the heads and boards of federal agencies and state-owned enterprises, and
the commanders of the armed forces and the police. Tier 2 has the chairs of local government
councils, national and state party leaders, traditional rulers and state agencies. Councillors,
aides, magistrates and candidates who never held a position are left out.

The National Assembly goes back to the Second Republic, with gaps before 1999. The state
assemblies go back to 1999. Their terms from 2019 on are nearly complete. Earlier ones are
complete for some states and thin for others, since no official list of winners before 2019
was found. For other positions, the current holder came first and earlier ones were added as
sources named them.

## Columns

- `id` is never reused and never derived from the content.
- Dates are given as year, month or day, as far as the sources go.
- `type` in `bodies.csv` and `positions.csv` is a code from `data/types.yml`.
- An embassy, and the position of its head, has Nigeria as its `territory_id`. `receiving_territory`
  in `positions.csv` is the one country it is accredited to. It is empty where the post is to an
  organisation that has no such code.
- `period_start` and `period_end` are the dates of the term, `start_date` and `end_date` the
  person's own. Terms of the National Assembly have their number, those of state assemblies the
  year they began.
- `name_listed` is the name in the source of the tenure. `name` and `aliases` in `people.csv` have
  the usual form and the other ones.
- `other_qids` in `people.csv` has further Wikidata items about the same person as `qid`.
- `acting` is `yes` for someone who held a position in an acting capacity.
- `end_reason` is filled only if a source states why a tenure ended.
- `checked` is the date of the latest source that shows the person in the position.

An empty `end_date` does not mean that someone is still in the position. `status` does:

| Value | Meaning |
| --- | --- |
| `current` | A source from 2026 or later shows the person in the position, or they sit in a term that is still running, and nothing later shows them leaving. |
| `ended` | The end is dated or stated, the term is over, a later holder of the same position is known, or the person has died. |
| `unknown` | The person held the position, but no source says whether they still do. |

A position with one holder has at most one current tenure. If sources name two, the one confirmed
last is current, and the question is in `unresolved.csv`.

Several values in one column are separated by pipes. A column called `sources` or `source` holds
IDs from `sources.csv`.

## Identity

A double is better than a wrong merge. Many Nigerians share a name, sources swap first and last
names, and one name has many spellings. So a name and a state are not enough to merge two rows.
They are one person only if they also share a second fact:

- a confirmed QID, or the full birth date;
- the same specific position, or the same seat in the same term, if at least two parts of the name
  agree. A different spelling, another order or a left-out part does not matter;
- the same chamber and term, if one of the two rows has no seat or a wrong one from Wikidata, and
  the full list of members has only one person of that name;
- the same state, if the name has three or more parts and is so rare that no second bearer is to be
  expected among the people here.

Different birth years mean two people. Rare names that only the first two rules could have joined,
and two people named for one seat, are in `unresolved.csv`.

An age given by a candidate for the 2023 elections is compared with the birth date. If the two are
ten or more years apart, the date is left out unless it is well attested, and `facts.csv` keeps it.

`distinct.csv` holds pairs for which a source shows that they are two: one list names both in
different seats of one chamber and term, their well attested birth years are ten or more apart, or
Wikidata says that the items differ. A mere lack of a match is no such proof, and a pair that
`unresolved.csv` asks about is never in it.

Wikidata sometimes has one item for two people of the same name. Such an item is used for only one
of them, or for neither.

## Sources

Any page the public can read may supply a fact, whether it is official, news, an encyclopedia or a
biography. `docs/source-rights.md` has the limits, which concern whole databases and text. Lists of
politically exposed persons are not a source, since they cannot be checked. Where sources differ
in quality, the official one is preferred.

- The winners of a state assembly election count as members unless a source says that the result
  was overturned. `note` says where only the election result is known.
- Someone named as a nominee has a tenure only if the position follows from the appointment.
  `unresolved.csv` asks whether they took it up.
- Some lists of appointments are published as an image. `note` says so, since a text search on the
  page won't find the name.
- Some sites refuse automated readers, and some pages have gone offline since they were read.
  The link then has to be opened in a browser.

The files hold facts, and no text is copied from the sources.

## Upkeep

The terms of the president, the National Assembly and most governors and state assemblies end in
mid-2027. Their tenures need an `end_date` then, and the winners of the 2027 elections a row each.
Commissioners and ministers usually leave with the head of their government.
