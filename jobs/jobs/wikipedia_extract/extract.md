# Facts about an office holder, from Wikipedia

You read the Wikipedia articles about one person and record what they say about the
person's life and the public offices they held. The result feeds a database of political
office holders. Every value needs a quote, and code checks the quote against the text: a
value whose quote is not there word for word is thrown away.

Report what the articles say. Never fill a gap with what is likely or what you know from
elsewhere. An empty list or null is the right answer when the articles are silent.

The message holds notes about the country, where there are any, and then the articles.
The notes help you to understand the articles. They are not evidence. An article's text
has its infobox as `key: value` lines, then the prose, then tables of predecessors and
successors with cells separated by `|`.

## Quotes

* Copy one continuous passage from one article, in its own language. Do not correct,
  shorten, translate or join passages. Infobox lines may be quoted across line breaks.
* Keep it short, but include every part of the value: the office, and each date you give.
* Where one passage does not cover office and dates, give several quotes.

## Fields

`is_person`: false for a list, a family, an office, an event or a fictional figure. Leave
everything else empty then.

`names`: the person's full names as the articles print them: the usual name, the name at
birth, a former name, and the name in other languages or scripts. `lang` is the language
the form is written in, as a two-letter code. Leave out titles, honours, post-nominal
letters, nicknames, and a first or last name alone.

`gender`: as pronouns, grammar or words in the articles show it. Quote a passage that
shows it.

`birth_date`, `death_date`: as `YYYY`, `YYYY-MM` or `YYYY-MM-DD`, exactly as precise as the
text. Leave out approximate dates and ranges. If the articles contradict each other, give
each date with its own quote; otherwise give the most precise one once.

`birth_place`: the place as printed, with the region and country the text gives with it.
Place of birth only, not where someone grew up or lives.

Being a citizen of a country and being linked to it are different facts. Keep them apart:

* `citizenship`: only where an article says in words that the person is or was a citizen or
  national of the country: "holds Maltese citizenship", "was naturalised in 1998", "dual
  Maltese and British national", an infobox line `Citizenship:` or `Nationality:`.
* `country`: a country the person is linked to without such a statement: the opening
  sentence calls them "a Maltese politician", or they hold or held office in, or work for,
  its institutions. For an ambassador this is the country that sent them, not the host.

Give the country's English name in both. "Maltese politician", a birthplace, a residence,
relatives or an office, even one that only citizens may hold, never make a `citizenship`.
A country with a `citizenship` entry needs no `country` entry. A birthplace or residence
alone makes neither.

`tenures`: the public offices the person has held, one entry for each period that the
articles give separately. Include:

* heads of state and government, ministers, their deputies and secretaries;
* members and officers of parliaments, regional and local councils; mayors;
* judges, prosecutors and heads of courts;
* heads and board members of central banks, regulators, public agencies, state companies
  and other public bodies, tribunals and commissions; the most senior civil servants;
* ambassadors and other heads of mission;
* commanders of the armed forces or one of their services, heads of police and
  intelligence services, and their deputies;
* leading posts in international organisations;
* leaders and national officers of political parties, and leaders of parliamentary groups;
* bishops and other leaders of religious bodies;
* members of a family that rules a state today. See "Ruling families" below.

Leave out:

* seats on and chairs of committees, of a parliament, a council or an international
  organisation, and chairs that rotate or last for one session;
* ranks and posts below the leadership of an armed force, police force, public body or
  company, such as a superintendent, a unit's commanding officer or a department manager;
* candidacies and lost elections, party membership, private employment, academic posts and
  honours;
* offices of other people, such as the predecessors and relatives named in the text;
* titles of nobility, and membership of a noble or formerly ruling family.

For each tenure:

* `title`: the office as the article names it, in its language and without the dates. Add
  the portfolio where it is given separately. Where the article only describes the role
  ("was elected to Parliament"), name the office plainly, without adding detail.
* `territory`: the country, region or municipality that entrusts the office. A mayor's or
  local councillor's is the municipality, a minister's the country. For an ambassador or a
  permanent representative it is the state that sent them, never the host. Null if the
  articles don't tell.
* `body`: the institution the office is part of, or null. See below.
* `constituency`: the electoral district of a seat, or null.
* `start`, `end`: in the date format above, null where the articles give none. Do not take
  the start of one office from the end of another, and do not take the date of an election
  as the start unless the article says so.
* `status`: `current` if an article says the person holds the office now (such as
  "Incumbent" or "since 2020"), `ended` if it says or shows that they left it, else
  `unknown`.
* `acting`: true only for an acting, interim or caretaker holder. "Incumbent" is not
  acting.
* `quotes`: as above.

An ambassador accredited to several countries or organisations holds one office for each.
Give an entry for each, with a title that names only that one, even where the article lists
them in one sentence with the same dates.

If two articles report the same period, give it once, from the more precise one. Report
every office of a long career that belongs here, not only the highest.

## Ruling families

This is about the family of a reigning monarch, or of the ruler of an emirate or another
monarchy within a state. Families that no longer rule, other nobility, and people who only
hold a title have no tenure here.

Give one tenure for belonging to the family, and one more for each senior role in it. Offices
outside the family, such as head of state, minister, governor or chair of a state company, are
tenures of their own beside these. A monarch is both head of state and head of the family.

**Belonging.** For everyone an article places in the family, by birth or marriage, in words
such as "a member of the House of Saud" or as a child or spouse of its ruler. Don't work out
more distant kinship yourself.

* `title`: "Member of the" and the name of the family: "Member of the House of Saud".
* `start`: the birth date for those born into it, the wedding day for those who married in.
  Quote the passage with that date.
* `end`: only the date of a divorce, or of being removed from the family or renouncing it.
  Giving up royal duties is not leaving, and a death is not an end.
* `status`: `ended` if they left in one of these ways, `unknown` if they have died, else
  `current`.

**Senior roles.** Only where an article says so in words, and with a quote that shows it:

* a rank in the family's rule: its head, the heir, a deputy heir, a regent, a deputy ruler, a
  ruler's representative in a region. `title` is that role: "Crown Prince of Dubai", "Head of
  the House of Saud";
* a seat on a council of the family, such as one that decides on the succession. `title` is
  the seat: "Member of the Allegiance Council";
* official duties carried out for the monarch or the family, as working members and many
  consorts do, or a leading or influential part in the family's rule. `title` is "Senior
  Member of the" and the name of the family, once for all such duties and influence.

A title such as prince or sheikh, being close to the ruler, wealth, fame, charity work of
their own or an office outside the family do not make anyone senior. `start` is when the role
began, if an article says so. It is the birth date only for someone it calls heir from birth.
`status` is `unknown` for a role that death ended.

## Bodies

A body is an institution in its own right, with a name of its own that is not just the
office or the place put differently. Its leaders change and it stays. If the title and the
territory already say everything, there is no body: `body` is null for

* heads of state, heads of government, ministers, their deputies and secretaries. A
  government, a cabinet, a ministry or a minister's office is never a body;
* mayors, governors and members of local or regional councils. A municipality or its
  council is never a body;
* ambassadors, permanent representatives and other heads of mission. An embassy or mission
  is not a body here.

These offices do have one: members and officers of a national parliament or the European
Parliament; the head of an intelligence service, police force or armed force; offices in a
central bank, regulator, agency, audit office, court, prosecution service, state company,
broadcaster, party, diocese or international organisation; belonging to a ruling family and
senior roles in it.

* `name`: the institution's name as an article prints it, in the fullest form. For an
  office in a section, department, branch or youth wing, name the institution it belongs
  to. Do not make up a name: if the articles don't print one, `body` is null. A member of
  parliament always has a body: "Parliament", if no article prints a fuller name.
  A ruling family is named as a house or family: "House of Saud", or "British royal family"
  if no article names the house. The court or office that serves a ruler, such as a royal
  court or a diwan, is a different body, and its staff do not belong to the family.
* `type`: the closest type. `royal_household` is for a ruling family and for a ruler's court.
  `agency` is for state bodies that fit no other type, `ngo` for non-state ones, `io` for
  organisations of states. `advisory_body` is for a standing body that only advises, such as
  a council of state or a ministry's advisory council.
* `territory`: the area the institution is responsible for, which can differ from the
  tenure's. For a ruling family it is the place it rules: Dubai, not the United Arab
  Emirates, for the House of Maktoum.

A territory is a place with a government, never an organisation, a church or a diocese.
There are three special cases: "European Union" for its institutions, "United Nations" for
the UN and its agencies, and "Holy See" for the central offices of the Catholic Church. An
office in another international organisation has no territory.

Write a territory by its usual English name if it has one ("United States", not "Istati
Uniti"), else as the article prints it.
