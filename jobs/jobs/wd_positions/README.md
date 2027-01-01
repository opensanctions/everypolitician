# Wikidata positions of a country

Run from `jobs/` with the cadre environment described under
[publishing to cadre](../../../pepkit/README.md#publishing-to-cadre), and with
`ANTHROPIC_API_KEY`, or the key for whichever provider `--model` names. A dry run needs
both, as it asks the model too.

```sh
python -m jobs.wd_positions de --limit 500 --output /tmp/positions-de.csv
python -m jobs.wd_positions de --write --output /tmp/positions-de.csv
```

The job imports every held position of one country: items under Q4164871
that someone holds (P39) and whose P17 or P1001 is the country, or, without P17, whose
P1001 lies in it. So the posts of Gibraltar are found although their P17 is mostly the
United Kingdom. Denmark and the Netherlands include what Wikidata files under their
kingdoms. Each run skips the positions that cadre already holds, so repeated runs with
`--limit` continue the import.
`--refresh` refetches Wikidata and refreshes the positions already in cadre.

The territory is the P1001 jurisdiction, else the territory the office directs (P2389),
else P17. An office whose territory does not resolve to exactly one cadre territory is
skipped. So is a local one, such as a mayor or a prefect, that names nothing below the
country: it would count as national. `local` in `data/classes.csv` marks those classes. A new position sits in the one organisation it directs (P2389), else
the one it is part of (P361). The organisation is created untyped if cadre does
not hold it. Only items with a headquarters or a parent organisation count as
organisations. Places, classes, other offices and cadre territories never do.

A new position gets its type from its classes (P31 and P279) if they are clear.
`data/classes.csv` lists the reviewed classes with the type each stands for, or none if a
class such as "minister" mixes several. The most specific of them above an item decide. The
position stays untyped, for `position_alignment`, if they disagree or have no type, or if
its name says otherwise, as "Deputy Minister of Health" does for a health minister. That
job never revisits a typed position, so a class belongs in the file only if nearly all of
its positions have the same type. A position cadre already held is never typed here.

Before creating anything, the job looks for it among what other sources brought to cadre
without a QID, with [`pepkit.resolve`](../../../pepkit/README.md#matching-and-typing). A
model is only asked where cadre has something similar that no other item has claimed. The
report's `decision`, and `body_action` for the body, say what became of each:

* `match`: it is certainly the one in `cadre_id`, which gains the QID and Wikidata's facts.
  Its label, territory, status and body stay, and a body is only added where it had none.
* `create`: cadre has nothing that is certainly the same. `likely` names possible doubles.
* `update` or, for a body, `link`: cadre already had the QID.

Diplomats are filed under the state that sends them, with the one they are accredited to
as the receiving territory. Both come from the classes of the item, such as "ambassador of
France", and from the mission it directs, never from its P17, which mostly names the
receiver. So a run for France brings in the ambassadors France sends, not those sent there.
A diplomat is skipped if the sender is unknown or contradictory, or if the post covers
several countries. A new mission gets the same two territories, and is left out if
Wikidata names another state as its operator. Existing positions and bodies are not moved.

A new body that is no mission lies in the office's territory, or in its own P1001
jurisdiction if that is a single one inside it. If its P1001 and P17 name only unrelated
territories, the office belongs to a body of another country, and the position is created
without a body.
