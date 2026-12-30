"""Find cadre's things by the Wikidata items they are recorded under."""

from collections.abc import Callable, Iterable, Sequence
from typing import Protocol

from cadet import NotFound, RecordRef

from pepkit.wikidata import Item


class Recorded(Protocol):
    """Anything cadre keeps records on: a territory, body, position or person."""

    @property
    def records(self) -> Sequence[RecordRef]: ...


def wd_ref(key: str) -> RecordRef:
    """Refer to a cadre record by its Wikidata QID."""
    return RecordRef(namespace="wikidata", key=key)


def aliases(item: Item) -> list[RecordRef]:
    """Refer to the QID a source supplied when Wikidata has since merged it."""
    return [wd_ref(item.requested)] if item.requested != item.qid else []


def lookup[T](get: Callable[[RecordRef], T], ref: RecordRef) -> T | None:
    """Read a cadre record, or None when cadre does not hold it."""
    try:
        return get(ref)
    except NotFound:
        return None


def by_qid[T: Recorded](things: Iterable[T]) -> dict[str, T]:
    """Index things already read from cadre by every QID they are recorded under."""
    return {r.key: t for t in things for r in t.records if r.namespace == "wikidata"}
