"""Record-addressed resources: what persons, positions, bodies, territories and
tenures share.

Each is addressed by its records, written as a merge patch with facts, merged by
moving records, and read as a typed row. `Resource` holds those steps once; a
resource's module declares one instance and keeps its own rules as functions.
"""

from collections import defaultdict
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, NamedTuple

from pydantic import BaseModel
from rigour.langs import LangStr
from sqlalchemy import ColumnElement, RowMapping, Table, func
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, InvalidWrite, NotFound
from cadre.keys import NAMESPACE_EP, validate_record_key
from cadre.logic.coded import differs, noun
from cadre.logic.distinct import (
    check_not_distinct,
    check_not_from,
    distinct_from,
    distinct_pairs,
    keep_marks,
    lock_rows,
    mark_distinct,
)
from cadre.logic.fact import (
    FactRow,
    Pick,
    add_facts,
    clean_facts,
    fact_values,
    record_fact_values,
)
from cadre.logic.merge import merge_into
from cadre.logic.operation import Operation
from cadre.logic.record import (
    Saved,
    WriteTarget,
    delete_resource,
    get_resource,
    get_resource_by_key,
    mark_changed,
    page_resources,
    resolve_records,
    resolve_ref,
    save_resource,
    update_resource,
)
from cadre.logic.split import check_leaving, move_records
from cadre.logic.text import label_after_split
from cadre.model import Rank
from cadre.shapes.common import RecordRef
from cadre.shapes.fact import FactsWrite

# A resource's rule, raising `Conflict` to refuse a merge: before anything moves, on the
# ids sorted so the first is the survivor; after, on the survivor's id.
CheckBefore = Callable[[AsyncConnection, Sequence[int]], Awaitable[None]]
CheckAfter = Callable[[AsyncConnection, int], Awaitable[None]]


class Resolved(NamedTuple):
    """The resource a write addresses, once its records are resolved."""

    # None when no resource holds any of the records, so the write creates one.
    id: int | None
    # Whether resolving merged several resources, for a writer whose derived state
    # the losers moved.
    merged: bool


@dataclass(frozen=True, eq=False)
class Resource[R: BaseModel]:
    """One kind of record-addressed resource: its table, its row model, its merge rules.

    Reach for an instance wherever a step is the same for every such resource;
    what differs between them is passed in here or stays a function of the
    resource's own module, never a subclass.
    """

    table: Table
    row: type[R]
    # Refuses a merge before anything moves, on the ids sorted so the first survives.
    check_before: CheckBefore | None = None
    # Refuses a merge the survivor would break a rule after, on the survivor's id.
    check_after: CheckAfter | None = None
    # Columns whose null is a value of its own, which a merge never fills from a loser.
    never_filled: frozenset[str] = frozenset()

    @property
    def name(self) -> str:
        return self.table.name

    def read(self, row: RowMapping) -> R:
        """Type a row of the resource's table."""
        return self.row(**row)

    async def get(self, conn: AsyncConnection, resource_id: int) -> R:
        return self.read(await get_resource(conn, self.table, resource_id))

    async def get_by_key(self, conn: AsyncConnection, namespace: str, key: str) -> R:
        return self.read(await get_resource_by_key(conn, self.table, namespace, key))

    async def page(
        self,
        conn: AsyncConnection,
        conditions: Sequence[ColumnElement[bool]],
        *,
        limit: int,
        offset: int,
        order: Sequence[ColumnElement[Any]] | None = None,
    ) -> tuple[list[R], int]:
        """Return one page of the live resources matching all conditions, and the total."""
        rows, total = await page_resources(
            conn, self.table, conditions, limit=limit, offset=offset, order=order
        )
        return [self.read(row) for row in rows], total

    async def resolve(
        self, conn: AsyncConnection, target: WriteTarget, op: Operation
    ) -> Resolved:
        """Find the resource a write addresses, merging first if its records name several.

        The path key and every `same_as` ref are resolved together: none held creates,
        one resource is the target, several are merged first and the survivor is the
        target. A key in the `ep` namespace is one of the application's own ids and
        must already exist. Without a key the write creates a resource whose only
        record is its `ep` record, so it may name no `same_as`.
        """
        path, same_as = target.ref, target.same_as
        if path is None:
            if same_as:
                msg = "A write without a record key creates; it cannot name same_as"
                raise InvalidWrite(msg, loc=("body", "same_as"))
            return Resolved(None, False)
        validate_record_key(path.namespace, path.key, loc=("path",))
        for i, ref in enumerate(same_as):
            validate_record_key(ref.namespace, ref.key, loc=("body", "same_as", i))
        held = await resolve_records(conn, self.name, [path, *same_as])
        if path not in held and path.namespace == NAMESPACE_EP:
            raise NotFound(f"No {noun(self.table)} with id {path.key}", loc=("path",))
        ids = sorted(set(held.values()))
        if not ids:
            return Resolved(None, False)
        survivor = await self.merge(conn, ids, op)
        return Resolved(survivor, len(ids) > 1)

    async def merge(
        self, conn: AsyncConnection, ids: Sequence[int], op: Operation | None
    ) -> int:
        """Merge the resources into the one with the lowest id; returns that id.

        One id, or several naming one resource, is a no-op. A mark or a rule that
        keeps two of the resources distinct, or a rule that the merged survivor would
        break, refuses the whole merge with `Conflict`. Reprocessing merges without an
        operation.
        """
        distinct = sorted(set(ids))
        survivor, losers = distinct[0], distinct[1:]
        if not losers:
            return survivor
        await lock_rows(conn, self.table, distinct)
        await check_not_distinct(conn, self.name, distinct)
        if self.check_before is not None:
            await self.check_before(conn, distinct)
        for loser in losers:
            await merge_into(conn, self.table, survivor, loser, self.never_filled, op)
        if self.check_after is not None:
            await self.check_after(conn, survivor)
        return survivor

    async def merge_refs(
        self, conn: AsyncConnection, refs: Sequence[RecordRef], op: Operation
    ) -> int:
        """Merge the resources holding the records; returns the survivor's id."""
        ids: list[int] = []
        for i, ref in enumerate(refs):
            loc = ("body", "records", i)
            ids.append(await resolve_ref(conn, self.name, ref, loc))
        return await self.merge(conn, ids, op)

    async def split(
        self,
        conn: AsyncConnection,
        source: int,
        refs: Sequence[RecordRef],
        columns: dict[str, Any],
        op: Operation,
        *,
        pick: Pick | None = None,
        distinct: bool = True,
    ) -> int:
        """Move records of a resource to a new one with these columns; returns its id.

        With `pick`, the columns picked from the facts on the moved records are saved
        with the rest. The two are marked distinct, unless something else already
        keeps them apart. Repicking the source is the caller's, as after a merge.
        """
        await get_resource(conn, self.table, source)
        await check_leaving(conn, self.table, source, refs)
        if pick is not None:
            values = await record_fact_values(conn, self.name, refs)
            columns = {**columns, **pick(values, columns)}
        row, _, _ = await save_resource(
            conn, self.table, None, columns, WriteTarget(None)
        )
        target = int(row["id"])
        await self.hand_over(conn, source, target, refs, op)
        if distinct:
            await mark_distinct(conn, self.name, source, target)
        return target

    async def split_into(
        self,
        conn: AsyncConnection,
        source: int,
        target: int,
        refs: Sequence[RecordRef],
        op: Operation,
    ) -> int:
        """Move records of a resource to another that is marked distinct from it.

        For a record that a split left on the wrong side. The mark is asked for since
        it says that the two were told apart, so that a mistyped id moves nothing.
        Returns the target's id; repicking both sides is the caller's.
        """
        loc = ("body", "into")
        if source == target:
            msg = f"A {noun(self.table)} can't be split into itself"
            raise InvalidWrite(msg, loc=loc)
        await lock_rows(conn, self.table, [source, target])
        await get_resource(conn, self.table, source)
        try:
            await get_resource(conn, self.table, target)
        except NotFound as exc:
            raise NotFound(exc.detail, loc=loc) from exc
        await check_leaving(conn, self.table, source, refs)
        if not await distinct_pairs(conn, self.name, [source, target]):
            name = noun(self.table).capitalize()
            msg = f"{name} {source} and {target} are not marked distinct"
            raise Conflict(msg, loc=loc)
        await check_not_from(conn, self.name, target, refs)
        await self.hand_over(conn, source, target, refs, op)
        await mark_changed(conn, self.table, [target])
        return target

    async def hand_over(
        self,
        conn: AsyncConnection,
        source: int,
        target: int,
        refs: Sequence[RecordRef],
        op: Operation,
    ) -> None:
        """Move records between two resources, for a split.

        Both keep the marks the source had, and the source gives up a label that only
        the moved facts back.
        """
        others = await distinct_from(conn, self.name, source)
        moved = await record_fact_values(conn, self.name, refs)
        await move_records(conn, self.table, source, target, refs, op)
        await keep_marks(conn, self.name, [source, target], others)
        if "label" in self.table.c:
            stored = (await get_resource(conn, self.table, source))["label"]
            kept = await fact_values(conn, self.name, source)
            label = label_after_split(stored, moved, kept)
            if label != stored:
                await update_resource(conn, self.table, source, {"label": label})
        await mark_changed(conn, self.table, [source])

    async def save(
        self,
        conn: AsyncConnection,
        existing_id: int | None,
        columns: dict[str, Any],
        target: WriteTarget,
        facts: FactsWrite | None,
        op: Operation,
        *,
        pick: Pick | None = None,
    ) -> Saved[R]:
        """Insert or update a resource, attach the write's records and add its facts.

        The facts attach to the record the write addresses, or to the `ep` record of
        a resource created without a key, and their author is the operation's
        account. With `pick`, the picked columns are computed first, from the facts
        the resource will hold after the write, the claims this write deprecates
        left out, and saved with the rest.
        """
        table = self.table
        rows: list[FactRow] = []
        if facts is not None:
            rows = clean_facts(self.name, facts)
        if pick is not None:
            stored: Mapping[str, Any] = {}
            values: dict[str, list[LangStr]] = defaultdict(list)
            deprecated = {w.claim for w in rows if w.rank == Rank.deprecated}
            if existing_id is not None:
                stored = dict(await get_resource(conn, table, existing_id))
                held = await fact_values(conn, self.name, existing_id)
                for prop, found in held.items():
                    values[prop] = [
                        v for v in found if (prop, v, v.lang) not in deprecated
                    ]
            for written in rows:
                if written.rank != Rank.deprecated:
                    value = LangStr(written.value, lang=written.lang)
                    values[written.prop].append(value)
            columns = {**columns, **pick(values, {**stored, **columns})}
        row, created, changed = await save_resource(
            conn, table, existing_id, columns, target
        )
        if rows:
            ref = target.ref or RecordRef(namespace=NAMESPACE_EP, key=str(row["id"]))
            if await add_facts(conn, self.name, ref, rows, op.account.id):
                await mark_changed(conn, table, [row["id"]])
                row = await get_resource(conn, table, row["id"])
                changed = True
        if changed:
            op.touch(self.name, row["id"])
        return Saved(self.read(row), created)

    async def repick(
        self, conn: AsyncConnection, ids: Sequence[int], pick: Pick
    ) -> int:
        """Recompute the picked columns of resources whose facts changed outside a write.

        A column that differs is updated and moves `changed_at`. Returns how many
        resources changed.
        """
        changed = 0
        for resource_id in ids:
            stored = dict(await get_resource(conn, self.table, resource_id))
            picked = pick(await fact_values(conn, self.name, resource_id), stored)
            if differs(stored, picked):
                values = {**picked, "changed_at": func.now()}
                await update_resource(conn, self.table, resource_id, values)
                changed += 1
        return changed

    async def update(
        self, conn: AsyncConnection, resource_id: int, columns: dict[str, Any]
    ) -> R:
        """Set columns of a resource outside a write, leaving `changed_at` to the caller."""
        return self.read(await update_resource(conn, self.table, resource_id, columns))

    async def delete(
        self, conn: AsyncConnection, resource_id: int, op: Operation
    ) -> None:
        """Delete a resource and its records, unless a row anywhere still refers to it."""
        await delete_resource(conn, self.table, resource_id, op)
