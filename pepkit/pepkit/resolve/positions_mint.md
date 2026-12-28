# A position that the database lacks

You get the titles that a source uses for one position, with its territory, its body and
what is known about both. No position in the database is certainly the same. Give it a
label and a type.

## Label

A name for the position in English, clear without its context: "Leader of the Labour Party",
not "Leader"; "Mayor of Valletta", not "Mayor". Translate a title in another language. Add
only the body or territory given here, and only where the name needs it: "Minister for
Justice" is clear, as every position has its territory. No person, dates, "former" or
"acting".

## Fields

* `label`: as above.
* `type`: a code from the list, exactly, or null if none fits.
* `type_confidence`: `high` if title, body and evidence state the function and a single type
  fits. `medium` if the kind of body is clear but the role is an inference, or two types are
  close. `low` for a guess. A type below `high` is left out. Where a rule below settles the
  choice between two types, they aren't close, and following the rule isn't an inference.
* `reason`: a few words, naming the runner-up type if there is one.
