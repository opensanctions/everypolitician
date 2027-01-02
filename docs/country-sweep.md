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

## Take stock and review gaps

Run `python -m pepkit inventory lu` before and after the sweep against the same
cadre environment. Replace `lu` with a territory code or ID. All commands include
subdivisions by default. Add `--exact` to inspect just the named territory.

Use the read-only lists during type alignment and cleanup.

```sh
python -m pepkit bodies lu --untyped
python -m pepkit positions lu --untyped
python -m pepkit positions lu --no-current
python -m pepkit tenures lu --undated
python -m pepkit tenures lu --open-before 2016
```

`--no-current` flags active positions without a recorded current holder. Check
the roster before assuming a vacancy. `--open-before` includes current and unknown
tenures that started before the cutoff. Choose a year or date appropriate to the
office and review long terms before making corrections.

Inventory prints JSON and the lists print JSON Lines. See the
[PepKit CLI guide](../pepkit/README.md#inspect-cadre) for setup and filters.
