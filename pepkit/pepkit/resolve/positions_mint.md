# A position that the database lacks

You get the titles that a source uses for one position, with its territory, its body and
what is known about both. No position in the database is certainly the same. Give it a
label and a type.

## Fields

* `label`: its name, by the rules below. The titles are the source's own: translate them, but
  don't replace them with another title.
* `basis`: as below.
* `type`: a code from the list, exactly, or null if none fits.
* `type_confidence`: `high` if title, body and evidence state the function and a single type
  fits. `medium` if the kind of body is clear but the role is an inference, or two types are
  close. `low` for a guess. A type below `high` is left out. Where a rule below settles the
  choice between two types, they aren't close, and following the rule isn't an inference.
* `reason`: a few words, naming the runner-up type if there is one.
