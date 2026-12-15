"""Import international organisations and their leadership by scope (eu, un, zz)."""

from dataclasses import dataclass

from pepkit.leadership import Body, Role, Roles

from jobs.wikidata.publish import Publisher
from jobs.wikidata.report import Report
from jobs.wikidata.runner import Session, run, select

BOARD = Role("board-member", "Board Member", "io.board_member")
SECRETARY = Role("secretary-general", "Secretary-General", "io.senior_official")


@dataclass(frozen=True)
class Organisation:
    scope: str
    prop: str
    title: str
    office: str
    generic: tuple[str, ...]
    co_targets: tuple[str, ...] = ()
    separate_secretary: bool = False

    def roles(self) -> Roles:
        head = Role("head", self.title, "io.head")
        seats = {self.prop: head, "P3320": BOARD}
        generic = {"Q2824523": BOARD, **dict.fromkeys(self.generic, head)}
        if self.separate_secretary:
            seats["P3975"] = generic["Q6501749"] = SECRETARY
        return Roles(
            seats,
            generic,
            offices={self.office: head},
            co_targets={self.office: set(self.co_targets)},
        )


# Scope is institutional. P17 often points to the host country. The UN and
# NATO heads also direct the Secretariat and North Atlantic Council respectively.
REGISTRY = {
    "Q8880": Organisation(
        "eu", "P488", "President", "Q8882", ("Q1255921",), separate_secretary=True
    ),
    "Q1065": Organisation(
        "un", "P3975", "Secretary-General", "Q81066", ("Q6501749",), ("Q220563",)
    ),
    "Q7817": Organisation(
        "un", "P1037", "Director-General", "Q62070236", ("Q1501800",)
    ),
    "Q7809": Organisation("un", "P488", "Director-General", "Q28784183", ()),
    "Q7184": Organisation(
        "zz", "P3975", "Secretary-General", "Q167662", ("Q6501749",), ("Q944947",)
    ),
    "Q7804": Organisation(
        "zz", "P169", "Managing Director", "Q20054152", ("Q484876", "Q19940089")
    ),
}


def discover(
    api: Session,
    report: Report,
    selected: set[str],
) -> tuple[Publisher, dict[str, Body]]:
    code = report.code
    job = Publisher(
        "wd_io",
        "io",
        "wikidata-io-seat",
        {code: api.client.get_territory(code)},
        "rigour",
    )
    keys = select({q for q, org in REGISTRY.items() if org.scope == code}, selected)
    items = api.wd.fetch_items(keys)
    bodies = {}
    for q in keys:
        item = items.get(q)
        if not item or item.qid != q:
            report.row("review", q, "missing or redirected registry entry")
            continue
        bodies[q] = Body(item, code, REGISTRY[q].roles())
    return job, bodies


if __name__ == "__main__":
    run(__doc__, {o.scope for o in REGISTRY.values()}, discover, "--all")
