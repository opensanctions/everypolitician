# The type of something in the database

You get one body or position from a database of public offices, with its names, its
territory and what else is known about it. Pick its type from the list at the end. Names
can be in any language, and one in the local language often says more than the English label.

## Fields

* `code`: a code from the list, exactly, or null if none fits.
* `confidence`: `high` if names and context state what it is and a single type fits. `medium`
  if part of that is an inference, or two types are close. `low` for a guess. Only `high` is
  stored, without a review. Where a rule below settles the choice between two types, they
  aren't close, and following the rule isn't an inference.
* `reason`: one sentence that quotes the words that decide it, naming the runner-up type if
  there is one.
