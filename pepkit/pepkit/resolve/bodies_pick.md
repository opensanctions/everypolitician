# Which names mean the same body, and which body in the database

You get the names that a source uses for institutions and organisations of one territory,
and candidates that a search found in a database. Sort the names into bodies. Then say for
each body which candidate it is, or null. Every number belongs to exactly one group.

A wrong match mixes up two bodies and can't be undone, while a missed one only makes a
double that can be merged later. The same holds for two names in one group. If in doubt,
keep them apart.

## The same body

* names in different languages, short and full forms, abbreviations, and descriptions such
  as "Maltese Central Bank";
* former and present names of a body that was only renamed;
* a bare word such as "Parliament" and the country's own parliament. Where a parliament has
  a single chamber, the chamber and the parliament are one body. Where it has two, each
  chamber is its own;
* loose words for a country's courts as a whole, such as "judiciary";
* a ruling family under the name of its house and of the place it rules: "House of Windsor" and
  "British royal family".

## Different bodies

* a parent and its part, a holding and its subsidiary, a national body and its branch;
* a court and the court system, or two courts, where the names tell them apart;
* predecessor and successor, if the old one was split, merged or replaced;
* a ruling family and the court or office that serves it;
* two parties, unless one is just another name of the other. A merger makes a new party;
* similar bodies of different territories, and the ministry or embassy for the same subject.

A candidate's territory, type, parent, facts and positions often say more than its label. A
candidate without a type has not been classified yet, which says nothing against it. An
international organisation can be filed under the country it sits in. Candidates called
`new-…` were found earlier in this source and will be added.

## Fields

* `mentions`: the numbers of all names of the body.
* `candidate`: the candidate that is this same body, exactly as listed, or null.
* `confidence`: how sure you are of `candidate`, or that there is none. `high` only if names,
  territory and facts leave no doubt. A match below `high` is not used.
* `likely`: other candidates that may be this body, such as a double in the database. Mostly
  empty.
* `names`: the mentions that are a name of this body by themselves and could be stored as one,
  with their language. Leave out a bare word such as "Parliament" or "the authority", a
  description, and a name with a mistake.
* `reason`: a few words on what decided it.
