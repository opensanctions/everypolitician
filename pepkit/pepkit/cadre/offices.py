"""Choose the positions whose holders cadre wants, and read their Wikidata items."""

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field

from cadet import CadreClient, Position

from pepkit.cadre.records import by_qid
from pepkit.parallel import parallel_map
from pepkit.wikidata import Item, WikidataClient
from pepkit.wikidata.positions import generic_positions
from pepkit.wikidata.tenures import Appointment

log = logging.getLogger(__name__)

UNASSESSED = (None, "unclassified")


def select_offices(client: CadreClient, areas: set[int]) -> list[Position]:
    """List the positions in the territories whose holders cadre wants, by its own rules.

    One without a type is in scope for cadre until someone has assessed it, but its
    holders are not worth importing before that.
    """
    here = [
        p for p in client.all_positions() if p.territory_id in areas and by_qid([p])
    ]
    typed = [p for p in here if p.position_type_code not in UNASSESSED]
    scoped = parallel_map(lambda p: client.position_exposure(p.id).in_scope, typed)
    chosen = [p for p, wanted in zip(typed, scoped, strict=True) if wanted]
    log.info(
        "%d positions with a QID: %d without a type, %d out of scope, %d to process",
        len(here),
        len(here) - len(typed),
        len(typed) - len(chosen),
        len(chosen),
    )
    return chosen


@dataclass
class Offices:
    """The chosen positions, found by any QID that stands for them."""

    items: dict[str, Item] = field(default_factory=dict)
    positions: dict[str, Position] = field(default_factory=dict)

    def of(self, term: Appointment) -> tuple[Item, Position]:
        """Return an appointment's office, and the position cadre holds for it."""
        assert term.position.item
        item = term.position.item
        return item, self.positions[item.qid]


def load_offices(wd: WikidataClient, positions: Iterable[Position]) -> Offices:
    """Read the items of positions, leaving out what doesn't name a single office."""
    owners = by_qid(positions)
    found = Offices()
    ambiguous = set()
    for qid, item in wd.fetch_items(sorted(owners)).items():
        if {qid, item.qid} & generic_positions():
            log.warning("Skipped %s: generic position", qid)
            continue
        for key in (qid, item.qid):
            other = found.positions.setdefault(key, owners[qid])
            if other.id != owners[qid].id:
                ambiguous.add(item.qid)
        found.items[qid] = item
    for qid, item in list(found.items.items()):
        if item.qid in ambiguous:
            log.warning("Skipped %s: its item stands for several positions", qid)
            del found.items[qid]
    return found
