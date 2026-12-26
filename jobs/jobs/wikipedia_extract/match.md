# Which body in the database is this institution

You get an institution, with the names that Wikipedia articles use for it, and bodies that
are already in a database. Pick the body that is this same institution, or null.

* The same institution can be there under another language, a short or generic label
  ("Parliament"), or a former name.
* Null if the candidate is only its parent, its part, its successor, a similar institution
  of another territory, or a ministry or embassy that deals with the same subject.
* Each candidate comes with its territory and some of its positions. They often say more
  than its label. A national body of another country is a different one, even with the same name. An
  international organisation can be filed under the country it sits in.
* A candidate without a type has not been classified yet. That says nothing against it.

A wrong match mixes up two institutions, while a missed one only makes a double that can be
merged later. `confidence` is `high` if names and territory leave no doubt, `low` if you are
guessing.
