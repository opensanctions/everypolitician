"""Tell who sends and who receives a diplomat or a mission on Wikidata.

No property says it reliably: an ambassador's country (P17) is mostly the receiving
state, sometimes the sending one. Both follow from the classes the item is in, such as
"ambassador of France" and "ambassador to Italy", and from the mission's operator.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import timedelta

from pepkit.cache import MAX_AGE
from pepkit.wikidata.model import Item
from pepkit.wikidata.sparql import SparqlClient

SENT_BY, SENT_TO = "Q29918328", "Q29918335"
# Head of mission, which ambassadors are under, and consul.
POSTS = ("Q1251687", "Q207978")
MISSION = "Q213283"
EMBASSIES = ("Q3917681", "Q2737008", "Q5244910")
CONSULATES = ("Q7843791", "Q61881945")

type Links = dict[str, set[str]]


@dataclass(frozen=True)
class Accreditation:
    """The places that may send and receive, as QIDs; more than one is a contradiction."""

    senders: frozenset[str] = frozenset()
    receivers: frozenset[str] = frozenset()


@dataclass
class Diplomacy:
    """What Wikidata's diplomatic classes and missions say, for looking items up in.

    Empty, it knows no diplomats and treats every office as an ordinary one.
    """

    # The places behind the classes "ambassador of X" and "ambassador to Y".
    sent_by: Links = field(default_factory=dict)
    sent_to: Links = field(default_factory=dict)
    # Every class of heads of mission and consuls.
    posts: set[str] = field(default_factory=set)
    missions: dict[str, Accreditation] = field(default_factory=dict)

    def of_office(self, item: Item) -> Accreditation | None:
        """Return the two sides of a diplomatic post, or None for any other office.

        Without a sender it is a diplomatic post all the same, and its country must
        not be taken for the one that sends it.
        """
        classes = {item.qid, *item.qids("P31"), *item.qids("P279")}
        senders = _places(self.sent_by, classes)
        receivers = _places(self.sent_to, classes)
        links = [*item.qids("P2389")] or [*item.qids("P361")]
        missions = [self.missions[q] for q in links if q in self.missions]
        for mission in missions:
            senders |= mission.senders
        if not receivers:
            receivers = {q for m in missions for q in m.receivers}
        if not (senders or receivers or classes & self.posts):
            return None
        return Accreditation(frozenset(senders), frozenset(receivers - senders))


def _places(sides: Links, classes: Iterable[str]) -> set[str]:
    return {place for c in classes for place in sides.get(c, ())}


def receivers(
    senders: set[str],
    hosts: set[str],
    jurisdictions: set[str],
    heads: set[str],
    kinds: tuple[bool, bool],
) -> set[str]:
    """Return who a mission is accredited to: whom its ambassador is sent to, else its host.

    `heads` are the places its ambassadors are sent to. Several share an embassy that
    covers more than one country, and the host is then the main one. The host counts
    for nothing at a mission to an organisation, nor where an embassy's jurisdiction is
    another country, such as the Holy See. `kinds` tells an embassy and a consulate,
    whose jurisdiction is a district.
    """
    hosts, heads = hosts - senders, heads - senders
    if heads:
        return hosts & heads or (heads if len(heads) == 1 else set())
    embassy, consulate = kinds
    elsewhere = jurisdictions - senders
    if consulate or (embassy and (not elsewhere or hosts & elsewhere)):
        return hosts
    return set()


def load_diplomacy(service: SparqlClient, max_age: timedelta = MAX_AGE) -> Diplomacy:
    """Read all diplomatic classes and missions.

    One plain query per property: the live service times out on combined ones.
    """

    def links(where: str) -> Links:
        found: Links = defaultdict(set)
        query = f"SELECT DISTINCT ?key ?value WHERE {{ {where} }}"
        for row in service.select(query, max_age):
            key, value = row["key"].item_id, row["value"].item_id
            if key and value:
                found[key].add(value)
        return found

    def under(roots: Iterable[str]) -> set[str]:
        return {
            key
            for root in roots
            for key in links(
                f"?key wdt:P279* wd:{root} . BIND(wd:{root} AS ?value)",
            )
        }

    mission = f"wdt:P31/wdt:P279* wd:{MISSION}"
    sent_by = links(f"?key wdt:P31 wd:{SENT_BY} ; wdt:P17 ?value")
    sent_to = links(f"?key wdt:P31 wd:{SENT_TO} ; wdt:P17 ?value")
    kinds = links(f"?key {mission} . ?key wdt:P31 ?value")
    operators = links(f"?key {mission} . ?key wdt:P137 ?value")
    hosts = links(f"?key {mission} . ?key wdt:P17 ?value")
    jurisdictions = links(f"?key {mission} . ?key wdt:P1001 ?value")
    # A ministry stands for its country. A population marks operators that are places.
    ministries = links(
        f"?mission {mission} ; wdt:P137 ?key . ?key wdt:P17 ?value . "
        "FILTER NOT EXISTS { ?key wdt:P1082 ?population }"
    )
    heads = links(
        f"?class wdt:P31 wd:{SENT_TO} ; wdt:P17 ?value . "
        "?post wdt:P31|wdt:P279 ?class ; wdt:P2389 ?key"
    )
    embassies, consulates = under(EMBASSIES), under(CONSULATES)
    missions = {}
    for key, types in kinds.items():
        senders = {
            place
            for operator in operators.get(key, ())
            for place in ministries.get(operator) or {operator}
        }
        accredited = receivers(
            senders,
            hosts.get(key, set()),
            jurisdictions.get(key, set()),
            heads.get(key, set()),
            (bool(types & embassies), bool(types & consulates)),
        )
        missions[key] = Accreditation(frozenset(senders), frozenset(accredited))
    return Diplomacy(sent_by, sent_to, under(POSTS), missions)
