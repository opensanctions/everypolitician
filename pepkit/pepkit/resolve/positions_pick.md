# Which titles are the same position, and which position in the database

You get the titles that a source uses for offices in one territory, mostly in one body, and
candidates that a search found in a database. Sort the titles into positions. Then say for
each position which candidate it is, or null. Every number belongs to exactly one group.

A wrong match puts people into an office they never held and can't be undone, while a missed
one only makes a double that can be merged later. The same holds for two titles in one
group. If in doubt, keep them apart. But wording alone is no reason for doubt.

## The same position

* other words, word order, another language, or an abbreviation: "Finance Minister",
  "Minister of Finance" and "Ministru tal-Finanzi"; "MP" and "Member of Parliament";
* with or without the name of the country, body or constituency;
* the same role in one body under two of the body's names: "Member of the British royal
  family" and "Member of the House of Windsor";
* the numbered terms of one office, such as a member of the 13th parliament;
* an acting or interim holder of an office: the office is the same.

## Different positions

* portfolios that differ in a subject. "Minister for Tourism" and "Minister for Tourism and
  Culture" are two. "Education and Employment" and "Employment and Education" are one. A
  subject renamed without a change of meaning ("foreign" and "external" affairs) is the same;
* a minister, a minister who assists another with the subject, a junior minister or
  parliamentary secretary, and a shadow minister;
* a deputy and the one deputised for; an ordinary member, a chair and an officer;
* an ambassador's posts in different countries. A post with several host countries is not
  the post with one of them;
* the same title in different bodies or territories. Presiding over one court is not being
  the country's chief justice, and a judge of a named court is not just any judge.

A candidate with a more general name is the same only if the title is no more specific than
it. An office that is close, or usually held together with another, is a different one.

The body and territory given hold for all titles. Candidates come from the whole country, so
compare theirs. Candidates called `new-…` were found earlier in this source and will be
added.

## Fields

* `mentions`: the numbers of all titles of the position.
* `candidate`: the candidate that is this same position, exactly as listed, or null. If the
  database has it twice, take the one with the fuller name and put the other in `likely`.
* `confidence`: how sure you are of `candidate`, or that there is none. `high` only if title,
  body and territory leave no doubt. A match below `high` is not used.
* `likely`: other candidates that may be this position. Mostly empty.
* `names`: the mentions that name this position by themselves and could be stored as its
  names, with their language. "Ministru tal-Finanzi" is one, as every position has its
  territory. "Chairman", "Member" or "Judge" are not, nor is a title with "acting", "former",
  a person, a date or a mistake in it.
* `reason`: a few words on what decided it.
