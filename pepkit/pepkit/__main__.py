"""Read-only cadre inspection commands."""

import argparse
import json
from datetime import UTC, datetime

from cadet import NotFound, Status, TenureStatus

from pepkit.cadre.client import connect
from pepkit.cadre.inventory import Inventory


def _cutoff(value: str) -> datetime:
    return datetime.strptime(value, "%Y" if len(value) == 4 else "%Y-%m-%d").replace(
        tzinfo=UTC
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("inventory", "bodies", "positions", "tenures"):
        sub = commands.add_parser(name)
        sub.add_argument(
            "territory", help="Territory code or ID, including subdivisions"
        )
        sub.add_argument("--exact", action="store_true", help="Exclude subdivisions")
        if name == "inventory":
            continue
        if name == "tenures":
            sub.add_argument("--position", type=int)
            sub.add_argument("--status", type=TenureStatus, choices=list(TenureStatus))
            dates = sub.add_mutually_exclusive_group()
            dates.add_argument("--undated", action="store_true")
            dates.add_argument("--open-before", type=_cutoff, metavar="YYYY[-MM-DD]")
        else:
            sub.add_argument("--status", choices=list(Status))
            types = sub.add_mutually_exclusive_group()
            types.add_argument("--type", dest="type_code")
            types.add_argument("--untyped", action="store_true")
            if name == "positions":
                sub.add_argument("--body", type=int)
                sub.add_argument(
                    "--no-current",
                    action="store_true",
                    help="Active positions without a recorded current holder",
                )
    args = vars(parser.parse_args(argv))
    command = args.pop("command")
    if args.get("no_current") and args["status"] not in (None, Status.active):
        parser.error("--no-current requires active positions")
    if args.get("open_before") and args["status"] == TenureStatus.ended:
        parser.error("--open-before excludes ended tenures")
    with connect() as client:
        try:
            scope = Inventory(client, args.pop("territory"), args.pop("exact"))
        except NotFound:
            parser.error("Unknown territory")
        if command == "inventory":
            print(json.dumps(scope.summary(), ensure_ascii=False, indent=2))
            return
        rows = (
            scope.tenures(**args)
            if command == "tenures"
            else scope.resources(command, **args)
        )
        for row in rows:
            print(json.dumps(row, ensure_ascii=False))


if __name__ == "__main__":
    main()
