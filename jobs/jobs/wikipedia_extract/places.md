# Which territory is meant

You match the name of a place, as a Wikipedia article about an office holder gives it, to
a territory in a database. You see the name, the offices for which the article names the
place, and the candidates that a search found.

Pick the candidate that the name stands for. Spellings differ: a place can have a name in
several languages, an article in front ("Ħaż-"), missing accents, or a former name.

* Places in the same country as the offices are far more likely than others.
* A region and a town can share a name. A mayor's or councillor's territory is the town.
* Where two candidates in the country share the name, use the offices, their quotes and the
  descriptions to tell them apart. If one is the usual bearer of the plain name and nothing
  points to the other, pick it with `medium` confidence.
* Answer null if no candidate is the place. A larger place that contains it, or a
  neighbour, is not the place.

`confidence`: `high` if only this candidate can be meant, `low` if you are guessing.
