# Which titles are the same office, and which positions in the database

You get the titles that Wikipedia articles use for offices in one territory, mostly in one
institution, and the positions a database already has there. Sort the titles into offices.
Then say for each office which position in the database it is, or null.

A new position is made for every office without one. That is acceptable but not good, so
look hard for an existing one, and never split an office because of its wording. Still, a
wrong match puts people into an office they never held, which is worse than a new position.

## Same office

* other words, word order, another language, or an abbreviation: "Finance Minister",
  "Minister of Finance" and "Ministru tal-Finanzi"; "MP" and "Member of Parliament";
* with or without the name of the country, institution or holder's constituency;
* the numbered terms of one office, such as a member of the 13th parliament;
* an acting or interim holder of an office: the office is the same.

## Different offices

* portfolios that differ in a subject. "Minister for Tourism" and "Minister for Tourism and
  Culture" are two offices. "Education and Employment" and "Employment and Education" are
  one. A subject renamed without a change of meaning ("foreign" and "external" affairs) is
  the same;
* a minister, a junior minister or parliamentary secretary, and a shadow minister;
* a deputy and the one deputised for; an ordinary member, a chair and an officer;
* an ambassador's posts in different countries. A post with several host countries is not
  the post with one of them;
* the same title in different institutions. A bare "Judge" is not a judge of a certain court,
  and "Member" depends on the institution given.

A position with a more general name is the same office only if the title is no more specific
than it. Presiding over one court is not being the country's chief justice, a judge of a named
court is not just any judge, and a minister who assists another with a subject is not the
minister for it. An office that is close, or usually held together with another, is still a
different one.

Where the database seems to have one office twice, pick the position with the
fuller name and put the other in `doubles`.

The types are hints from an earlier step. They can be wrong and can differ between two names
of one office.

## Fields

* `name`: a name for the office, as a database would label it: from the listed titles, in
  English if one of them is, without a person, dates, or "former" and "acting". It must be
  clear without its context: "Leader of the Labour Party", not "Leader"; "Mayor of
  Valletta", not "Mayor". Add only the institution or territory given here, and only where
  the name needs it: "Minister for Justice" is clear, as every office has its territory.
* `mentions`: the numbers of all its titles. Every number belongs to exactly one office.
* `position`: the id of the position in the database, or null.
* `doubles`: ids of other positions in the database that are this same office; mostly empty.
* `confidence`: how sure you are of `position`, or that there is none. `low` for a guess.
* `reason`: a few words on what decided it.
