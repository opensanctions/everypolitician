# Royal households

In some countries, the Gulf states above all, the ruling family holds power beside the
formal government. We model both.

## Bodies

- A ruling house is a body of type `royal_household`: House of Saud, House of Thani,
  Hashemites, House of Windsor. Its territory is the one it rules, so the Al Maktoum
  belong to Dubai, not to the UAE.
- Only bring in houses that rule today. The Habsburgs are of no interest.
- The court that serves the ruler, such as a royal court or an Amiri Diwan, is a body of its
  own with the same type. Its staff are not members of the family.

## Positions

- `royal_household.member`: one per house, "Member of the House of Saud". Everyone a source
  places in the house holds it, by birth or by marriage. Don't work out kinship ourselves.
- `royal_household.senior_member`: everyone with a part in the family's rule or its official
  duties.
  - The head of the house, the heir, and seats on a family council are each a position of
    their own.
  - Working members, who carry out official duties for the monarch or the house, and members
    with a leading or influential part in its rule share one per house, "Senior Member of the
    House of Saud". Much power in a ruling family comes without a formal seat.
- A senior member is also a plain member. Keep both tenures.
- The monarch is also `head_of_state`, and a prince who is a minister also holds that
  position. Keep each as a separate tenure.

Only senior members are PEPs through the house. A plain member with no other covered
position is out of scope, and cadre deletes their details after a while. A source must state
the role, duties or influence that make someone senior. A title such as prince or sheikh,
closeness to the ruler, wealth, or an office outside the family is not enough.

## Dates

- Born into the house: the membership starts on the birth date.
- Married in: it starts on the wedding day, and ends with a divorce if there is one.
- Removed or renounced: it ends on that day. Giving up royal duties is not leaving.
- Don't write an end for a death. cadre ends the tenures of the dead itself.
- If the date isn't known, leave it out.
- A senior position starts with the role, such as being named heir, even if that is as a
  child.

## Children

- Nobody under 18 is exposed, whatever they hold. cadre keeps only their records, tenures
  and life dates.
- Import them anyway, with their birth date and memberships. When they turn 18 cadre
  assesses them like anyone else, and an heir becomes a PEP.
- cadre has thrown their name away by then, so the job has to run again to bring it back.
  Re-run the jobs for a house regularly.
- cadre can't tell that someone is a child without a birth date. If a source suggests it
  but gives no date, leave them out.
