# Country sweeps

For when a customer asks about a country, or we find a hole in its coverage. A rough
playbook: adapt it to the country, and update it when a job is added.
`evidence-chain.md` explains the order of the steps.

1. **Take stock:** what cadre holds, what is missing, which jobs cover the country.
2. **Territories:** `wd_territories`, if subdivisions are missing.
3. **Bodies:** `wd_bodies`, then `body_alignment` for their types. Later steps build on both.
4. **Positions:** `wd_positions`. Run `wd_municipal` first if Wikidata has an item for nearly
   every mayor.
5. **Types:** `body_alignment` again for the bodies that came with the positions, then
   `position_alignment`, so that `wd_holders` has positions to follow.
6. **Holders:** `wd_holders`, and `wd_leaders` for state-owned enterprises, parties and
   sports bodies.
7. **Wikipedia:** `wikipedia_extract`, with its `place` and `publish`.
8. **Zavod crawlers:** `zavodftm_import` for each that covers the country. Compare dates
   first, as terms dated differently end up twice.
9. **Types again**, for bodies and positions added since.
10. **Clean up** across all sources: doubles, terms that never ended, contradictory dates,
    wrong types, important positions without a holder. See `fixing-data.md` and,
    for doubles, `merging.md`.
