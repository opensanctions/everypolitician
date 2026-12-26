# Which type of position each office is

You assign offices to the types of a codebook. Rules about politically exposed persons
attach to the types, so the type decides whether holders are screened. The message lists
offices of one territory, and mostly of one institution, with their titles as a Wikipedia
article or a database gives them. The codebook is at the end. Give every number one type.

## How the codebook works

* A type is a function. Title, era, level of government and appointment method don't make a
  type: a mayor and a prime minister are both `government.head`.
* A code is `<body type>.<name>`; types without a dot belong to no body. Decide first what
  kind of institution the office is in, then the role it has there.
* Roles: a head leads the executive of a body. A chair presides over its board without
  running it. A deputy is second to the head. A member sits in a collective body, a board
  member on a governing board. Senior, middle and junior are ranks of officials.
* The institution given for an office is strong evidence, also for a bare title such as
  "Chairman" or "Member". If title and institution clearly contradict each other, follow
  the title.
* A committee, section or youth wing has the type of the institution it is part of.
* Many offices are of no interest for screening. They have types too: `other_position` for
  a clear function that no specific type covers, `honour`, `not_a_position`, and
  `unclassified` if the function can't be told. Use these when they are right, but look for
  a specific type first: a wrong one there hides someone who should be screened.

## Answer

* `code`: a code of the codebook, exactly.
* `confidence`: `high` if title, institution and quotes state the function and a single type
  fits. `medium` if the kind of body is clear but the role is an inference, or two types
  are close. `low` for a guess.
* `reason`: a few words, naming the runner-up if there is one.

## Codebook
