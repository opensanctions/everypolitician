"""The rules read from a tenure's dates: which are one term, when it ended, its status."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from rigour.dates import ended_before, prefix_interval, starts_after
from rigour.langs import LangStr

from cadre.logic import dates
from cadre.logic.distinct import Pair
from cadre.model import Tenure, TenureDates, TenureStatus

# The dates of one end of a tenure, its own and its term's: one source's start date
# agrees with another's term start.
Dated = Sequence[str | None]
# Each date column, the Occupancy property it is picked from, and whether the earliest
# or the latest of the most precise values wins.
DATE_FACTS = {
    "start_date": ("startDate", dates.earliest),
    "term_start": ("periodStart", dates.earliest),
    "end_date": ("endDate", dates.latest),
    "term_end": ("periodEnd", dates.latest),
    "declaration_date": ("declarationDate", dates.latest),
}


def compatible_tenures(a: Tenure, b: Tenure) -> bool:
    """Tell whether two tenures can describe the same term, by their dates.

    Each date is compared with the same date of the other tenure only; the
    declaration date, a day the office was held, never contradicts.
    """
    x, y = a.dates, b.dates
    pairs = zip(x.starts + x.ends, y.starts + y.ends, strict=True)
    return all(dates.compatible(m, n) for m, n in pairs)


def same_term(a: Tenure, b: Tenure) -> bool:
    """Tell whether two tenures of one pair are one term, strictly enough to fold unasked.

    No same-named date may contradict. Then either both the starts and the ends fit, if
    only to the year: of two terms that start in one year, the first also ends in it. Or
    one of them agrees at month precision, since nobody starts or leaves one job twice in
    a month, and the other is missing on one side. Only stated dates count, as an inferred
    end can change after the fold. A tenure without dates is never anyone's term. Explicit
    merges only need `compatible_tenures`.
    """
    if not compatible_tenures(a, b):
        return False
    x, y = a.dates, b.dates
    if fit(x.starts, y.starts) and fit(x.ends, y.ends):
        return True
    starts_agree = agree_at_month(x.starts, y.starts)
    ends_agree = agree_at_month(x.ends, y.ends)
    return (starts_agree and undated_on_a_side(x.ends, y.ends)) or (
        ends_agree and undated_on_a_side(x.starts, y.starts)
    )


def fit(a: Dated, b: Dated) -> bool:
    """Tell whether any date of one tenure's end fits any of the other's.

    One is the coarser form of the other, or both name one month: a term and its
    member can start some days apart.
    """
    return agree_at_month(a, b) or any(
        m is not None and n is not None and dates.compatible(m, n) for m in a for n in b
    )


def agree_at_month(a: Dated, b: Dated) -> bool:
    """Tell whether any date of one tenure's end names the month of any of the other's."""
    return any(dates.same_month(m, n) for m in a for n in b)


def undated_on_a_side(a: Dated, b: Dated) -> bool:
    """Tell whether one of the tenures has no date for the end."""
    return any(all(d is None for d in side) for side in (a, b))


def sole_term_match(
    tenure: Tenure, group: Sequence[Tenure], apart: Collection[Pair]
) -> Tenure | None:
    """Return the one other tenure of the group that is the tenure's term, if exactly one.

    A pair in `apart`, marked distinct, is never one term.
    """
    matches = [
        t
        for t in group
        if t.id != tenure.id
        and frozenset({t.id, tenure.id}) not in apart
        and same_term(tenure, t)
    ]
    return matches[0] if len(matches) == 1 else None


def mutual_term_match(
    tenure: Tenure, group: Sequence[Tenure], apart: Collection[Pair]
) -> Tenure | None:
    """Return the tenure's sole term match in the group, if the tenure is its sole match too.

    The rule is not transitive, so a tenure that matches two others which contradict
    each other is ambiguous, and stays for a human or a job; only a match that is
    unambiguous from both sides folds.
    """
    match = sole_term_match(tenure, group, apart)
    if match is None:
        return None
    back = sole_term_match(match, group, apart)
    return match if back is not None and back.id == tenure.id else None


def foldable_pair(
    group: Sequence[Tenure], apart: Collection[Pair]
) -> tuple[Tenure, Tenure] | None:
    """Find the first tenure, by id, that has a mutual term match, and that match."""
    for a in group:
        b = mutual_term_match(a, group, apart)
        if b is not None:
            return a, b
    return None


@dataclass(frozen=True)
class TenureContext:
    """What a tenure's dates are read against, beyond the tenure itself."""

    # The holder's death date.
    died: str | None = None
    # The date the position, its own body or its own territory was dissolved.
    dissolved: str | None = None
    # Whether its territory was dissolved, nobody knows when.
    territory_gone: bool = False
    # The end of each term of the position's body, by the month the term started in.
    calendar: Mapping[str, str] = field(default_factory=dict)


def pick_tenure_columns(
    facts: Mapping[str, Sequence[LangStr]],
    columns: Mapping[str, Any],
    context: TenureContext,
) -> dict[str, Any]:
    """Pick a tenure's date columns from its date facts, then `ended_on` and status.

    Dates are always picked, so a date with no fact is null. Bind `context` with
    `functools.partial` to pass this as a `Pick`.
    """
    picked: dict[str, Any] = {
        column: choose(facts.get(prop, []))
        for column, (prop, choose) in DATE_FACTS.items()
    }
    found = TenureDates(**picked)
    now = datetime.now(UTC)
    picked["ended_on"] = tenure_ended_on(found, now, context)
    stored = TenureStatus(columns.get("status") or TenureStatus.unknown)
    picked["status"] = tenure_status_from_dates(found, stored, now, context).value
    return picked


def tenure_ended_on(
    found: TenureDates, now: datetime, context: TenureContext
) -> str | None:
    """Derive the date a tenure counts as over from, leaving its dates and status alone.

    Only an undated end can use the legislative calendar, which contributes here
    and never to folding. A later declaration shows the holder was still in office.
    The holder's death and the dissolution of the position, its body or its territory
    can shorten any of these ends.
    """
    candidate = found.end_date or found.term_end
    if candidate is None:
        candidate = found.declaration_date
        start = found.term_start or found.start_date
        inferred = context.calendar.get(start[:7]) if start else None
        # A declaration within a partially dated term end cannot refine it.
        if inferred is not None and (
            candidate is None
            or prefix_interval(candidate).start < prefix_interval(inferred).end
        ):
            candidate = inferred
    cuts = [d for d in (candidate, context.died, context.dissolved) if d is not None]
    candidate = dates.earliest(cuts)
    if candidate is None or not ended_before(candidate, now):
        return None
    return str(candidate)


def tenure_status_from_dates(
    found: TenureDates, stored: TenureStatus, now: datetime, context: TenureContext
) -> TenureStatus:
    """Derive whether a tenure is current or ended from its dates, else keep `stored`.

    The dates only ever say current or ended, so a status a job set is never
    overwritten with unknown. A term that runs on says nothing about the member, who
    may have left early. A holder's past death, or a past dissolution of the position,
    its body or its territory, ends the tenure whatever its dates say; a date still to
    come is ignored.
    """
    start, end, term_end = found.start_date, found.end_date, found.term_end
    cuts = (context.died, context.dissolved)
    derived = TenureStatus.unknown
    if context.territory_gone or any(
        d is not None and ended_before(d, now) for d in cuts
    ):
        derived = TenureStatus.ended
    elif start is not None and starts_after(start, now):
        derived = TenureStatus.unknown
    elif end is not None:
        ended = ended_before(end, now)
        derived = TenureStatus.ended if ended else TenureStatus.current
    elif term_end is not None and ended_before(term_end, now):
        derived = TenureStatus.ended
    return stored if derived == TenureStatus.unknown else derived
