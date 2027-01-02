"""Read-only cadre summaries and review queues scoped by territory."""

from collections import Counter, defaultdict
from collections.abc import Iterator
from datetime import datetime
from itertools import batched
from typing import Any

from cadet import Body, CadreClient, Position, Status, Tenure, TenureStatus
from rigour.dates import ended_before

_Row = dict[str, Any]


def _undated(t: Tenure) -> bool:
    return not any(
        (t.start_date, t.end_date, t.term_start, t.term_end, t.declaration_date)
    )


def _resource(x: Body | Position) -> _Row:
    row = x.model_dump(
        mode="json",
        include={
            "id",
            "label",
            "territory_id",
            "status",
            "parent_id",
            "body_id",
            "body_type_code",
            "position_type_code",
        },
    )
    row["records"] = [{"namespace": r.namespace, "key": r.key} for r in x.records]
    return row


class Inventory:
    """Inspect one territory, including descendants unless exact is requested."""

    def __init__(self, client: CadreClient, territory: str, exact: bool = False):
        self.client = client
        root = client.get_territory(
            int(territory) if territory.isdecimal() else territory
        )
        self.territory = root.code or root.id
        # Fetch one generation at a time instead of paging through the world.
        seen = {root.id}
        parents = [] if exact else [root.id]
        while parents:
            children = {
                row["id"]
                for batch in batched(parents, 100)
                for row in client.pages("territories", params={"parent": list(batch)})
            }
            parents = sorted(children - seen)
            seen.update(parents)
        self.ids = sorted(seen)

    def _resources(
        self,
        kind: str,
        untyped: bool = False,
        type_code: str | None = None,
        body: int | None = None,
    ) -> Iterator[Body | Position]:
        aligned = False if untyped else None
        for ids in batched(self.ids, 100):
            if kind == "bodies":
                yield from self.client.all_bodies(
                    territory=list(ids), aligned=aligned, body_type=type_code
                )
            else:
                yield from self.client.all_positions(
                    territory=list(ids),
                    aligned=aligned,
                    position_type=type_code,
                    body=body,
                )

    def _terms(
        self, positions: dict[int, str], status: TenureStatus | None = None
    ) -> Iterator[Tenure]:
        for ids in batched(positions, 100):
            for t in self.client.all_tenures(position=list(ids), status=status):
                if t.position_id in positions:
                    yield t

    def summary(self) -> _Row:
        """Count scoped resources and people with resolved tenure links."""
        result: _Row = {"territory": self.territory, "territories": len(self.ids)}
        active = set()
        positions = {}
        for kind in ("bodies", "positions"):
            counts = Counter({s.value: 0 for s in Status})
            counts.update(total=0, untyped=0)
            for x in self._resources(kind):
                counts["total"] += 1
                counts[x.status.value] += 1
                code = x.body_type_code if isinstance(x, Body) else x.position_type_code
                counts["untyped"] += int(code is None)
                if isinstance(x, Position):
                    positions[x.id] = x.label
                    if x.status == Status.active:
                        active.add(x.id)
            result[kind] = counts
        terms = Counter({s.value: 0 for s in TenureStatus})
        terms.update(total=0, undated=0)
        people = set()
        for t in self._terms(positions):
            terms["total"] += 1
            terms[t.status.value] += 1
            terms["undated"] += int(_undated(t))
            if t.person_id is not None:
                people.add(t.person_id)
                if t.status == TenureStatus.current and t.position_id is not None:
                    active.discard(t.position_id)
        result["positions"]["without_current_holder"] = len(active)
        return dict(result, persons=len(people), tenures=terms)

    def resources(
        self,
        kind: str,
        *,
        untyped: bool = False,
        type_code: str | None = None,
        status: str | None = None,
        body: int | None = None,
        no_current: bool = False,
    ) -> Iterator[_Row]:
        """List bodies or positions, optionally checking active positions for holders."""
        if kind not in ("positions", "bodies"):
            raise ValueError(kind)
        pending = {}
        for x in self._resources(kind, untyped, type_code, body):
            if status and x.status != status:
                continue
            if not no_current:
                yield _resource(x)
            elif isinstance(x, Position) and x.status == Status.active:
                pending[x.id] = x
        counts: dict[int, Counter[str]] = defaultdict(Counter)
        held = set()
        for t in self._terms({i: p.label for i, p in pending.items()}):
            if t.position_id is not None:
                counts[t.position_id][t.status.value] += 1
                if t.status == TenureStatus.current and t.person_id is not None:
                    held.add(t.position_id)
        for i, p in pending.items():
            if i not in held:
                yield dict(
                    _resource(p),
                    tenures={s.value: counts[i][s.value] for s in TenureStatus},
                )

    def tenures(
        self,
        *,
        position: int | None = None,
        status: TenureStatus | None = None,
        undated: bool = False,
        open_before: datetime | None = None,
    ) -> Iterator[_Row]:
        """List tenures, respecting partial start dates when testing age."""
        positions = {
            p.id: p.label
            for p in self._resources("positions")
            if position is None or p.id == position
        }
        for t in self._terms(positions, status):
            if undated and not _undated(t):
                continue
            if open_before:
                start = t.start_date or t.term_start
                if (
                    t.status == TenureStatus.ended
                    or not start
                    or not ended_before(start, open_before)
                ):
                    continue
            assert t.position_id is not None
            yield dict(
                t.model_dump(
                    mode="json", exclude={"created_at", "updated_at", "changed_at"}
                ),
                position_label=positions[t.position_id],
            )
