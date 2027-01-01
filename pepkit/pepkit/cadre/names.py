"""Name the positions that a job puts together from a role and a body."""

import logging
from collections import Counter
from collections.abc import Collection, Iterator

from pepkit.cadre.publish import Publisher
from pepkit.llm import Failure, Inference
from pepkit.naming import Fragments, name_positions, naming_task
from pepkit.wikidata import Item, WikidataClient, label
from pepkit.wikidata.lang import languages
from pepkit.wikidata.positions import GivenName, Position
from pepkit.wikidata.tenures import Body

log = logging.getLogger(__name__)
# The office held by the head of an organisation.
HEAD = "P2388"
# Names in the body's own language: official name, native label.
OWN_NAMES = ("P1448", "P1705")
MAX_NAMES = 5
# What the properties of a body say about whom they name.
SEATS = {
    "P169": "the highest-ranking executive of the body",
    "P1037": "the person who manages the body",
    "P488": "the person who presides over the body or its board",
    "P3975": "the secretary-general of the body",
    "P3320": "a member of the board",
    "P5052": "a member of the supervisory board",
}


def name_offices(
    llm: Inference,
    model: str,
    wd: WikidataClient,
    job: Publisher,
    bodies: Collection[Body],
) -> None:
    """Name every office with holders that has no Wikidata item to take a name from.

    An office that gets no name, or the same as another office of its body, is left
    without one and noted as an issue. `prepare` then refuses it.
    """
    heads = wd.fetch_items(
        sorted({q for b in bodies for c in b.item.best(HEAD) if (q := c.qid)})
    )
    asked: dict[str, tuple[Body, Position]] = {}
    questions = []
    for body in bodies:
        for role, office in body.offices.items():
            if office.item or not office.terms:
                continue
            id = f"{body.item.qid} {role.key}"
            asked[id] = body, office
            questions.append(_fragments(id, job, body, office, heads))
    note = naming_task(model).note
    for answer in name_positions(llm, model, questions):
        body, office = asked[answer.id]
        if isinstance(answer, Failure):
            body.issue(office.role.key, f"no name from the model: {answer.error}")
            continue
        given = answer.output
        office.name = GivenName(given.name, note, given.reason)
        if given.basis == "knowledge":
            body.issue(office.role.key, f"review title {given.name}: {given.reason}")
    for body in bodies:
        _refuse_doubles(body)


def _name(office: Position) -> str:
    if office.name:
        return office.name.value
    return label(office.item) if office.item else ""


def _refuse_doubles(body: Body) -> None:
    counts = Counter(
        name.casefold() for office in body.offices.values() if (name := _name(office))
    )
    for role, office in body.offices.items():
        if office.name and counts[office.name.value.casefold()] > 1:
            body.issue(role.key, f"another role is also named {office.name.value}")
            office.name = None


def _fragments(
    id: str, job: Publisher, body: Body, office: Position, heads: dict[str, Item]
) -> Fragments:
    return Fragments(
        id=id,
        titles=(office.role.title,),
        generic=True,
        body=tuple(dict.fromkeys(_body_names(body.item)))[:MAX_NAMES],
        territory=job.areas[body.area].label,
        details=tuple(_details(body, office, heads)),
    )


def _body_names(item: Item) -> Iterator[str]:
    yield label(item)
    for prop in OWN_NAMES:
        for claim in item.best(prop):
            if claim.monolingual:
                yield claim.monolingual[1]
    if not {"eng", "mul"} & {lang for lang, _ in languages(item.labels)}:
        yield from sorted({name for _, name in languages(item.labels)})


def _details(body: Body, office: Position, heads: dict[str, Item]) -> Iterator[str]:
    for lang, text in languages(sorted(body.item.descriptions)):
        if lang == "eng":
            yield f"Description of the body: {text}"
            break
    for prop in sorted({t.prop for t in office.terms} & SEATS.keys()):
        # A qualifier can narrow a member to the chair, which the property doesn't say.
        if body.roles.seats.get(prop) == office.role:
            yield f"The source uses it for: {SEATS[prop]}"
    dedicated = {o.item.qid for o in body.offices.values() if o.item}
    for claim in body.item.best(HEAD):
        head = heads.get(claim.qid or "")
        # One that another role of the body has says nothing about this one.
        if head and head.qid not in dedicated and (title := label(head)):
            yield f"Office of the head: {title}"
    others = sorted(r.title for r in body.offices if r != office.role)
    if others:
        yield f"Other roles in the body: {'; '.join(others)}"
