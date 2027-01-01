# Chinese office-holders

People who hold or held leading positions in China, with a source for every row and enough
facts to tell namesakes apart. All files are maintained by hand.

| File | Content |
| --- | --- |
| `people.csv` | One row per person. |
| `facts.csv` | Single facts about a person or a tenure, each with its source URL: the birth and death dates on which sources disagree, birth dates from disambiguation pages and single web pages, and the constituency of each NPC deputy. |
| `positions.csv` | One row per position. |
| `party.csv` | Tenures in the party's central bodies. |
| `state.csv` | Tenures in the leading positions of the state. |
| `provinces.csv` | Tenures of the four leaders of each province. |
| `npc.csv` | Tenures of deputies to the National People's Congress. |
| `sources.csv` | Every source, with its URL. The licence is named for whole lists and datasets under an open one. |
| `unresolved.csv` | Contradictions and gaps for a person to decide. |

## Scope

`party.csv` has the members and alternates of the Central Committee from the 8th to the 20th
term. From the 7th term on, it also has the bodies the committee elects: the Politburo, its
Standing Committee, the Secretariat, the chairmen and general secretaries, and the Central
Military Commission.
For the military commission, it has chairmen and vice-chairmen from the 8th term on, and
ordinary members only from the 14th. Its standing committees and working groups are left out.

`state.csv` has the president and vice-president, the premier, vice-premiers, state councillors, the
secretary-general and every minister of the State Council, the chairman, vice-chairs and
secretary-general of the NPC Standing Committee, the chairman of the national CPPCC, and the heads of the Supreme People's Court, the
Supreme People's Procuratorate and the National Supervisory Commission. It starts with the 8th
congress in March 1993. The state's own Central Military Commission is left out.

`provinces.csv` has the party secretary, the governor (mayor, or chairman of an autonomous
region), the chair of the people's congress and the chair of the CPPCC committee, for the 31
provinces of the mainland, for everyone in the position since January 1993.

`npc.csv` has everyone who sat in the National People's Congress from the 11th to the 14th,
including those who left early. Three people whose election to the 14th was declared invalid before the first session
are not listed.

## People

- `id` is never reused and never derived from the content.
- `name_zh` is in simplified characters, `name_hant` in traditional ones.
- Dates are given as year, month or day, as far as the sources go. A birth date on the first of
  the month is cut to the month, since sources often use it for an unknown day.
- Where sources disagree on a birth or death date, the column has the part they share, or every
  value if the years differ. `facts.csv` lists each value with the URL of its source.
- `birth_place` is as Chinese Wikipedia gives it, in the names of the time.
- `qid_status` is `confirmed` if the person's article or item agrees with the listing on a second
  fact, such as the position, the delegation or the birth date. For a full member of the Central
  Committee, a top position in a ministry or province during the same term counts. Otherwise it is `candidate`, and `none`
  if no item is known.
- `zhwiki_revision` is the revision of the article that was read.
- `opensanctions_id` is filled where a published OpenSanctions dataset names the same QID, or has
  one deputy of that name in the same delegation. Two IDs mean the dataset has the person twice.
  An ID that stands for several of the people here is left out, unless the QID shows whose it is.
- `distinct_from` names people who are easily confused with this one.

## Tenures

- `term` is the number of the Central Committee in `party.csv`, and of the National People's Congress
  in `npc.csv` and `state.csv`. The CPPCC's terms have the same numbers. `period_start` and `period_end` are its dates,
  `start_date` and `end_date` the person's own.
- `period_end` is also filled for the current term, as precisely as the end has been announced.
  The 20th ends with the congress called for the second half of 2027. `end_date` stays empty until
  the person leaves.
- The Central Committee's own term runs from the closing day of one party congress to the next.
  The bodies it elects follow a day or a few later.
- A body stays in place until the next Central Committee elects its successor, so a full
  term ends on the day of that election.
- People purged between 1966 and 1973 often kept their seat on paper. Their tenure ends with
  the term unless a formal decision is known, and `note` says when they lost power.
- Someone expelled from the party leaves on the day the expulsion was announced. If that
  day is not known, the tenure ends with the plenum that confirmed it, and `note` says so.
- `start_reason` is `elected`, `by-election`, `replacement` (next on the list, in Hong Kong and Macau), `appointed`, `promoted`, `reinstated` or
  `continued`. `end_reason` is `term end`, `resigned`, `removed`, `replaced`, `promoted`,
  `election void` or `died`. An election is void if the Standing Committee later annulled it.
- For deputies, `constituency` is the delegation. If someone moved, it has the electing unit first
  and each later delegation after it. `facts.csv` has one row for each, with the `tenure_id`.
- `occupation` helps to tell namesakes apart. For the 14th congress it is the post given in Chinese
  Wikipedia's list. For earlier ones it is the post named when someone joined or left during the term.
- Deputies leave on the day of the decision by the body that elected them. Where only the
  announcement by the Standing Committee is dated, `note` says so. The same goes for the start of a
  by-election. For the 11th and 12th congress most decisions are undated in public, so
  `unresolved.csv` does not ask about them.
- In `state.csv`, someone who stays in a position over several congresses has one row for each.
  Where they were in it before March 1993, `note` gives the earlier start.
- `provinces.csv` has one row for an unbroken time in a position. Its `term` and `period_*` are empty.
  Governors count from the day they became acting governor, and `note` says when that ended.
- The dates of chairs of people's congresses and CPPCC committees are often only the start or end of
  the term in the source, mostly before 2008.
- In `state.csv` and `provinces.csv`, `end_reason` is filled only for the end of a term, a death and a
  removal that the source states. An empty one means the reason was not recorded.
- An empty `end_date` means the person still holds the position, an empty `start_date` that the
  start is not known.

Several values in one column are separated by pipes. A column called `sources` holds IDs from
`sources.csv`.

## Identity

A double is better than a wrong merge. Two rows are one person only if they share a confirmed QID,
a name and birth month, or a name and a continuous specific post. Two seats in one congress are always two
people. Across congresses, name and delegation alone do not make one person: the pair is in
`unresolved.csv`. The exception is a rare name in the same delegation in two consecutive congresses,
or in two consecutive Central Committees. A name is rare if the frequency of its surname and given name
among the people here puts it at less than five in a million, or two in a million for a given
name of one character. `note` says where this was used. It is not used for the military delegation, which is known to
have had two people of one rare name, nor between the 11th and 12th congress, where the number of re-elected
deputies here already reaches the published one. Wikipedia's note that a deputy was re-elected counts as the second fact, and so
does a disambiguation page that names the congress, if only one deputy in it has the name. An article link alone
is not proof, since namesakes often share one. Someone listed in several terms without an article
is one person per term, with a question in `unresolved.csv`, unless the list tells them apart by
birth year or post. Different gender or incompatible birth dates mean two people.

## Sources

Any page the public can read may supply a fact, whether it is official, news, an encyclopedia or a
biography. `docs/source-rights.md` has the limits, which concern whole databases and text. Where
sources differ in quality, the official one is preferred.

| Value | Where it comes from |
| --- | --- |
| Birth and death date | `birth_date_source`, `death_date_source`. If sources disagree, `facts.csv` has each value with its URL. |
| `birth_place`, and a date from `zhwiki-article` | The person's Chinese Wikipedia article, at `zhwiki_revision`. |
| `name_hant`, `name_en`, `aliases`, and a date from `wikidata` | The Wikidata item in `qid`, and the Wikipedia article. |
| Birth date from `zhwiki-namesakes` or `web-page` | `facts.csv`, with the URL of the page. |
| Constituency | `facts.csv`, with the URL. |
| A start or end on which sources disagree | `facts.csv`, with the `tenure_id` and both URLs. The row of the tenure has the one followed. |
| Everything about a tenure | `sources` in the row of the tenure. |

The files hold facts, and no text is copied from the sources.
