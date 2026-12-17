"""Import international organisations and their leadership by scope (eu, un, zz)."""

import argparse
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from pepkit.cadre.publish import Publisher
from pepkit.cadre.report import Report, csv_report, publish_bodies
from pepkit.cadre.session import Session, session
from pepkit.wikidata.positions import Role, Roles
from pepkit.wikidata.tenures import Body

from jobs.wd_io_screen import candidates

ALIGNMENTS = {
    "deputy": "io.deputy",
    "chief-economist": "io.senior_official",
    "envoy-syria": "io.representative",
    "board-member": "io.board_member",
    "secretary-general": "io.senior_official",
    "head": "io.head",
}

BOARD = Role("board-member", "Board Member")
SECRETARY = Role("secretary-general", "Secretary-General")


@dataclass(frozen=True)
class Organisation:
    scope: str
    prop: str
    title: str
    office: str | None
    generic: tuple[str, ...]
    co_targets: tuple[str, ...] = ()
    separate_secretary: bool = False

    secondary: dict[str, Role] = field(default_factory=dict)
    additional_offices: dict[str, Role] = field(default_factory=dict)
    head_key: str = "head"

    def roles(self) -> Roles:
        head = Role(self.head_key, self.title)
        seats = {self.prop: head, "P3320": BOARD}
        generic = {
            "Q2824523": BOARD,
            **dict.fromkeys(self.generic, head),
            **self.secondary,
        }
        if self.separate_secretary:
            seats["P3975"] = generic["Q6501749"] = SECRETARY
        return Roles(
            seats,
            generic,
            offices=({self.office: head} if self.office else {})
            | self.additional_offices,
            co_targets={self.office: set(self.co_targets)} if self.office else {},
        )


# Scope is institutional. P17 often points to the host country. The UN and
# NATO heads also direct the Secretariat and North Atlantic Council respectively.
REGISTRY = {
    "Q571118": Organisation(
        "eu", "P1037", "Director", None, ("Q1162163",), head_key="director"
    ),
    "Q124795462": Organisation(
        "eu", "P488", "Chair", None, ("Q140686",), head_key="chair"
    ),
    "Q1058594": Organisation("zz", "P1037", "Director-General", None, ("Q1501800",)),
    "Q192177": Organisation(
        "zz", "P3975", "Secretary-General", None, ("Q6501749", "Q10855085")
    ),
    "Q1192641": Organisation(
        "zz", "P488", "President", None, ("Q1255921",), separate_secretary=True
    ),
    "Q54129": Organisation(
        "un", "P1037", "Director-General", "Q111363853", ("Q1501800",)
    ),
    "Q161718": Organisation("un", "P1037", "Administrator", "Q24558593", ()),
    "Q8886": Organisation("eu", "P488", "President", "Q735587", ("Q1255921",)),
    "Q5413070": Organisation(
        "eu", "P1037", "European Chief Prosecutor", "Q67916516", ()
    ),
    "Q149964": Organisation("eu", "P488", "President", "Q20007743", ()),
    "Q135418656": Organisation("un", "P488", "Special Envoy", "Q135418678", ()),
    "Q641576": Organisation(
        "un", "P169", "Executive Director", "Q27929550", ("Q267936",)
    ),
    "Q82151": Organisation(
        "un", "P1037", "Director-General", "Q66566041", ("Q1501800",)
    ),
    "Q201054": Organisation(
        "un", "P3975", "Secretary-General", "Q42591216", ("Q6501749",)
    ),
    "Q41550": Organisation(
        "zz", "P3975", "Secretary-General", "Q27929540", ("Q6501749",)
    ),
    "Q41984": Organisation(
        "zz", "P1037", "Director-General", "Q65782205", ("Q1501800",)
    ),
    "Q488981": Organisation("zz", "P488", "President", "Q131994204", ("Q1255921",)),
    "Q42262": Organisation(
        "zz", "P1037", "Director-General", "Q5280526", ("Q1501800",)
    ),
    "Q8880": Organisation(
        "eu", "P488", "President", "Q8882", ("Q1255921",), separate_secretary=True
    ),
    "Q1065": Organisation(
        "un",
        "P3975",
        "Secretary-General",
        "Q81066",
        ("Q6501749",),
        ("Q220563",),
        additional_offices={
            "Q117403541": Role("envoy-syria", "United Nations Envoy to Syria")
        },
    ),
    "Q7817": Organisation(
        "un", "P1037", "Director-General", "Q62070236", ("Q1501800",)
    ),
    "Q7809": Organisation("un", "P488", "Director-General", "Q28784183", ()),
    "Q7184": Organisation(
        "zz",
        "P3975",
        "Secretary-General",
        "Q167662",
        ("Q6501749",),
        ("Q944947",),
        secondary={"Q66712770": Role("deputy", "Deputy Secretary-General")},
    ),
    "Q7804": Organisation(
        "zz",
        "P169",
        "Managing Director",
        "Q20054152",
        ("Q484876", "Q19940089"),
        secondary={
            "Q25378518": Role("deputy", "Deputy Managing Director"),
            "Q712212": Role("chief-economist", "Chief Economist"),
        },
    ),
}


def discover(
    api: Session,
    report: Report,
    selected: set[str],
) -> tuple[Publisher, dict[str, Body]]:
    registry = candidates()
    code = report.code
    job = Publisher(
        "wd_io",
        "io",
        "wikidata-io-seat",
        {code: api.client.get_territory(code)},
        "rigour",
        ALIGNMENTS,
    )
    scoped = {q for q, org in REGISTRY.items() if org.scope == code}
    if outside := selected - scoped:
        raise ValueError(f"Outside the candidate set: {sorted(outside)}")
    keys = sorted(selected or scoped)
    items = api.wd.fetch_items(keys)
    bodies = {}
    for q in keys:
        if registry[q]["scope"] != code:
            raise ValueError("Registry scope mismatch for " + q)
        item = items.get(q)
        if not item or item.qid != q:
            report.row("review", q, "missing or redirected registry entry")
            continue
        bodies[q] = Body(item, code, REGISTRY[q].roles())
    return job, bodies


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scopes", nargs="*", type=str.lower)
    parser.add_argument("--all", action="store_true", dest="all")
    parser.add_argument("--body", action="append", metavar="QID", default=[])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="Publish to cadre")
    mode.add_argument("--dry-run", action="store_true", help="Preview only (default)")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--output", type=Path, help="Directory for a CSV per scope")
    args = parser.parse_args()
    codes = sorted({o.scope for o in REGISTRY.values()})
    if bool(args.scopes) == args.all or set(args.scopes) - set(codes):
        parser.error(f"Choose from {', '.join(codes)} or --all")
    if args.body and len(args.scopes) != 1:
        parser.error("--body requires one scope")
    if not os.environ.get("CADRE_API_TOKEN"):
        parser.error("CADRE_API_TOKEN is required to inspect cadre")
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    with session(args.refresh) as api:
        for i, code in enumerate(codes if args.all else dict.fromkeys(args.scopes)):
            with csv_report(args.output, code, i) as report:
                job, bodies = discover(api, report, set(args.body))
                publish_bodies(
                    api.client,
                    api.wd,
                    api.service,
                    job,
                    bodies,
                    report,
                    api.author,
                    not args.write,
                    require_holder=True,
                )


if __name__ == "__main__":
    main()
