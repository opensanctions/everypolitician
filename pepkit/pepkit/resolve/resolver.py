"""Take a source's mentions through every step, each building on the last."""

from collections.abc import Iterable

from cadet import CadreClient, Territory

from pepkit.keys import clean, make_key
from pepkit.llm import Inference
from pepkit.resolve.bodies import Bodies
from pepkit.resolve.evidence import (
    BodyMention,
    Decision,
    Mention,
    OfficeMention,
    Scope,
    Source,
    Wording,
)
from pepkit.resolve.plan import Plan
from pepkit.resolve.positions import Positions
from pepkit.resolve.territories import Place, Territories, place_of
from pepkit.resolve.world import GLOBAL, World

# Titles shown with a body, as they say what kind of body it is.
TITLES = 5


class Resolver:
    """Find the bodies and positions a source means in cadre, or plan new ones.

    Use it in any job that has names rather than ids. It settles the territory, then
    the body in it, then the position in both. A double can be merged later while a
    wrong match has to be found and split, so it only accepts matches that are certain.

    Pass everything that may be the same thing in one batch. Call `write` on a batch's
    plan before resolving the next, so that it finds what the first one added.
    """

    def __init__(
        self, client: CadreClient, llm: Inference, model: str, source: Source
    ) -> None:
        self.client = client
        self.llm = llm
        self.model = model
        self.source = source

    def resolve(
        self, mentions: Iterable[Mention], home: Territory | None = None
    ) -> Plan:
        """Decide what each mention is, without writing anything.

        `home` is the country the batch is about, where its places are looked for first.
        The bodies of offices are resolved with them and needn't be listed.
        """
        world = World(self.client)
        args = world, self.llm, self.model, self.source
        given = list(mentions)
        offices = [m for m in given if isinstance(m, OfficeMention)]
        bodies = {id(m): m for m in given if isinstance(m, BodyMention)}
        bodies |= {id(o.body): o.body for o in offices if o.body}
        places = Territories(*args).settle([*offices, *bodies.values()], home)
        decided_bodies = Bodies(*args).run(
            self._bodies(bodies.values(), offices, places)
        )
        by_body = Plan(self.source, decided_bodies)
        wordings, lost = self._offices(offices, by_body, places)
        return Plan(self.source, decided_bodies, Positions(*args).run(wordings) + lost)

    def _bodies(
        self,
        mentions: Iterable[BodyMention],
        offices: Iterable[OfficeMention],
        places: dict[Place, Territory],
    ) -> list[Wording]:
        titles: dict[int, list[str]] = {}
        for office in offices:
            if office.body:
                titles.setdefault(id(office.body), []).append(office.text)
        found: dict[str, Wording] = {}
        held: dict[str, list[str]] = {}
        for mention in mentions:
            territory = _territory(mention, places)
            key = mention.id or make_key(
                territory.id if territory else None, mention.text
            )
            wording = _add(found, key, mention.text, Scope(territory), mention)
            if territory is None and mention.territory:
                place = f"Place, not found in the database: {mention.territory}"
                wording.details = _merged(wording.details, [place])
            held.setdefault(key, []).extend(titles.get(id(mention), []))
        for key, wording in found.items():
            if offered := list(dict.fromkeys(sorted(held[key])))[:TITLES]:
                wording.details.append(f"Offices in it: {'; '.join(offered)}")
        return list(found.values())

    def _offices(
        self,
        mentions: Iterable[OfficeMention],
        bodies: Plan,
        places: dict[Place, Territory],
    ) -> tuple[list[Wording], list[Decision]]:
        """Place each title in its territory and body, and return those without one."""
        found: dict[str, Wording] = {}
        lost: dict[str, Wording] = {}
        for mention in mentions:
            territory = _territory(mention, places)
            decision = bodies.of(mention.body) if mention.body else None
            body = decision.thing if decision else None
            # Sources often name the country that a member represents instead.
            if body and (territory is None or body.territory.code == GLOBAL):
                territory = body.territory
            within = None
            if decision and body is None:
                within = decision.wordings[0].text
            scope = Scope(territory, body, within)
            key = mention.id or make_key(
                territory.id if territory else None,
                mention.body.text if mention.body else None,
                mention.text,
            )
            _add(found if territory else lost, key, mention.text, scope, mention)
        why = "No certain territory"
        return [*found.values()], [
            Decision("open", [wording], notes=[why]) for wording in lost.values()
        ]


def _territory(mention: Mention, places: dict[Place, Territory]) -> Territory | None:
    if isinstance(mention.territory, Territory):
        return mention.territory
    return places.get(place_of(mention)) if mention.territory else None


def _add(
    found: dict[str, Wording], key: str, text: str, scope: Scope, mention: Mention
) -> Wording:
    identified = mention.id is not None
    wording = found.setdefault(key, Wording(key, text, scope, identified=identified))
    wording.mentions.append(mention)
    wording.details = _merged(wording.details, mention.details)
    wording.aliases = _merged(wording.aliases, mention.aliases)
    return wording


def _merged(old: list[str], new: Iterable[str]) -> list[str]:
    """Add what isn't there yet, however it is written."""
    known = {clean(text): text for text in [*new, *old]}
    return [*old, *(t for k, t in known.items() if k not in {clean(o) for o in old})]
