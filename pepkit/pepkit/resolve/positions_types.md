## Choosing a type

Rules about politically exposed persons attach to the types, so the type decides whether
holders are screened. A wrong type is worse than none.

* A type is a function. Title, era, level of government and appointment method don't make a
  type: a mayor and a prime minister are both `government.head`.
* A code is `<body type>.<name>`; types without a dot belong to no body. Decide first what
  kind of body the position is in, then the role it has there.
* A head leads a body. A deputy is second to the head. A member sits in a collective body, a
  board member on a governing board. Senior, middle and junior are ranks of officials.
* A chair has the chair type of the body, such as `soe.chair`, if there is one. The chair of an
  agency or regulator is its head, unless the title, the description or the other positions of
  the body show a separate chief executive, such as a CEO or director general: then the chair
  is a board member. If nothing shows one, there is none.
* The body is strong evidence, also for a bare title such as "Chairman". If title and body
  clearly contradict each other, follow the title. A body without a type has not been
  classified yet, which says nothing.
* A committee, section or youth wing has the type of the body it is part of. Its officers don't
  lead that body: every officer of a party's wing or section, and every party secretary below
  the leadership, is `party.senior_official`. `party.board_member` needs a seat on the
  governing body of the party itself. A regional or local branch is no section: its leader is
  `party.head` or `party.chair`, as in a party of its own.
* A standing body that only advises is an `advisory_body`, whoever it advises: a head of state,
  a parliament or a single ministry. Whoever presides over it is `advisory_body.head`, and
  every other seat, a deputy's too, is `advisory_body.member`. Its name or description must
  show that it only advises, as "advisory" and "consultative" do. Otherwise a public
  commission or board decides or administers, and its members are `agency.board_member`.
* A body is what it does, not what it is called. A council of state that judges is a `court`,
  one that governs is the `government`, and a consultative assembly that votes on laws is a
  `legislature`. A single adviser sits on no body: an adviser to a head of state or
  government is `government.senior_staff`.
* A seat on a body that was set up for a single task, such as revising a law, is
  `other_position`, for its chair too.
* `court` types are for the judiciary. An appeals board or tribunal outside it is an agency,
  with a head and board members.
* A minister leads a portfolio of the government, whatever body the position is filed in.
* `agency.head` and `agency.deputy` lead the whole institution. `agency.senior_official` needs
  a top civil service office or grade, such as Permanent Secretary: "senior" or "director"
  alone doesn't show it. `agency.staff` includes heads of internal divisions, their deputies
  and support staff. If a director's remit is unclear, so is the rank.
* Many positions are of no interest for screening. They have types too, and a wrong one of
  these hides someone who should be screened, so look for a specific type first:
  * `other_position`: a clear function that no specific type covers, such as a physician at a
    named clinic.
  * `honour`: an honour, title of nobility, court rank or ceremonial office without a function.
  * `not_a_position`: an occupation, a bare grade or rank that names no body, or no role at all.
  * `unclassified`: a public role whose body or function can't be told.
