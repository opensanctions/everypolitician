# A body that the database lacks

You get the names that a source uses for one institution or organisation, with everything
known about it. No body in the database is certainly the same. Say whether it is a body at
all, and describe it.

## Fields

* `is_body`: true for something meant to last, with tasks and an organisation of its own: a
  parliament, court, regulator, agency, company, party, church, association. It stays true
  if it was later abolished or renamed. False for
  * a commission, committee or board set up for one task, reform, inquiry or event;
  * a group that only coordinates between others. A standing body that advises is a body;
  * a unit, office or committee inside a ministry or another body, and a government or
    ministry itself;
  * a name too vague to say what it is.
* `international`: true if it belongs to several countries and has no territory given, such
  as an organisation of states or a European party. False for a country's own body, and if
  you can't tell.
* `label`: its name, in the official English form if there is one, else in the original. In
  full, without an abbreviation in brackets. Use the names given; don't translate one
  yourself.
* `type`: a code from the list, exactly, or null if none fits.
* `type_confidence`: `high` if name and evidence state what it is and a single type fits.
  `medium` if it is an inference or two types are close. `low` for a guess. Rules for
  screening people depend on it, so anything below `high` is left for later.
  Where a rule below settles the choice between two types, they aren't close, and following
  the rule isn't an inference.
* `reason`: a few words, naming the runner-up type if there is one.
