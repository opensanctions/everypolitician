"""The rules read from a tenure's dates: which are one term, when it ended, its status."""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from rigour.dates import ended_before, prefix_interval, starts_after
from rigour.langs import LangStr

from cadre.logic import dates
from cadre.model import Tenure, TenureStatus

# The dates two tenures must agree on to describe one term.
DATED = ("start_date", "end_date", "term_start", "term_end")
# The columns that date a term's start, and its end: one source's start date agrees
# with another's term start.
STARTS = ("start_date", "term_start")
ENDS_OF_TERM = ("end_date", "term_end")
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
    return all(dates.compatible(getattr(a, n), getattr(b, n)) for n in DATED)


def same_term(a: Tenure, b: Tenure) -> bool:
    """Tell whether two tenures of one pair are one term, strictly enough to fold unasked.

    No same-named date may contradict. The starts or the ends agree at month
    precision on both sides, since nobody starts or leaves one job twice in a month,
    and the other pair agrees too or is missing on one side. A tenure without dates
    is never anyone's term. Explicit merges only need `compatible_tenures`.
    """
    if not compatible_tenures(a, b):
        return False
    starts_agree = agree_at_month(a, b, STARTS)
    ends_agree = agree_at_month(a, b, ENDS_OF_TERM)
    starts_settled = starts_agree or undated_on_a_side(a, b, STARTS)
    ends_settled = ends_agree or undated_on_a_side(a, b, ENDS_OF_TERM)
    return (starts_agree or ends_agree) and starts_settled and ends_settled


def agree_at_month(a: Tenure, b: Tenure, columns: Sequence[str]) -> bool:
    """Tell whether any of the columns on one tenure names the month of any on the other."""
    return any(
        dates.same_month(getattr(a, x), getattr(b, y)) for x in columns for y in columns
    )


def undated_on_a_side(a: Tenure, b: Tenure, columns: Sequence[str]) -> bool:
    """Tell whether one of the tenures has none of the columns."""
    return any(all(getattr(t, c) is None for c in columns) for t in (a, b))


def sole_term_match(tenure: Tenure, group: Sequence[Tenure]) -> Tenure | None:
    """Return the one other tenure of the group that is the tenure's term, if exactly one."""
    matches = [t for t in group if t.id != tenure.id and same_term(tenure, t)]
    return matches[0] if len(matches) == 1 else None


def mutual_term_match(tenure: Tenure, group: Sequence[Tenure]) -> Tenure | None:
    """Return the tenure's sole term match in the group, if the tenure is its sole match too.

    The rule is not transitive, so a tenure that matches two others which contradict
    each other is ambiguous, and stays for a human or a job; only a match that is
    unambiguous from both sides folds.
    """
    match = sole_term_match(tenure, group)
    if match is None:
        return None
    back = sole_term_match(match, group)
    return match if back is not None and back.id == tenure.id else None


def foldable_pair(group: Sequence[Tenure]) -> tuple[Tenure, Tenure] | None:
    """Find the first tenure, by id, that has a mutual term match, and that match."""
    for a in group:
        b = mutual_term_match(a, group)
        if b is not None:
            return a, b
    return None


def pick_tenure_columns(
    facts: Mapping[str, Sequence[LangStr]],
    columns: Mapping[str, Any],
    died: str | None,
    dissolved: str | None,
    calendar: Mapping[str, str],
) -> dict[str, Any]:
    """Pick a tenure's date columns from its date facts, then `ended_on` and status.

    Dates are always picked, so a date with no fact is null. `died` is the holder's
    death date, `dissolved` the date the position or its own body was dissolved.
    The calendar contributes only to `ended_on`, never to folding.
    """
    picked: dict[str, Any] = {
        column: choose(facts.get(prop, []))
        for column, (prop, choose) in DATE_FACTS.items()
    }
    now = datetime.now(UTC)
    picked["ended_on"] = tenure_ended_on(picked, now, died, calendar, dissolved)
    stored = TenureStatus(columns.get("status") or TenureStatus.unknown)
    status = tenure_status_from_dates(picked, stored, now, died, dissolved)
    picked["status"] = status.value
    return picked


def tenure_ended_on(
    picked: Mapping[str, Any],
    now: datetime,
    died: str | None,
    calendar: Mapping[str, str] | None = None,
    dissolved: str | None = None,
) -> str | None:
    """Derive the date a tenure counts as over from without changing the tenure's dates or status.

    Only an undated end can use the legislative calendar. A later declaration
    shows the holder was still in office. The holder's death and the dissolution
    of the position or its body can shorten any of these ends.
    """
    candidate = picked["end_date"] or picked["term_end"]
    if candidate is None:
        candidate = picked["declaration_date"]
        start = picked.get("term_start") or picked.get("start_date")
        inferred = calendar.get(start[:7]) if calendar and start else None
        # A declaration within a partially dated term end cannot refine it.
        if inferred is not None and (
            candidate is None
            or prefix_interval(candidate).start < prefix_interval(inferred).end
        ):
            candidate = inferred
    cuts = [d for d in (candidate, died, dissolved) if d is not None]
    candidate = dates.earliest(cuts)
    if candidate is None or not ended_before(candidate, now):
        return None
    return str(candidate)


def tenure_status_from_dates(
    picked: Mapping[str, Any],
    stored: TenureStatus,
    now: datetime,
    died: str | None,
    dissolved: str | None = None,
) -> TenureStatus:
    """Derive whether a tenure is current or ended from its dates, else keep `stored`.

    The dates only ever say current or ended, so a status a job set is never
    overwritten with unknown. A term that runs on says nothing about the member, who
    may have left early. A holder's past death, or a past dissolution of the position
    or its body, ends the tenure whatever its dates say; either date still to come is
    ignored.
    """
    start, end, term_end = picked["start_date"], picked["end_date"], picked["term_end"]
    derived = TenureStatus.unknown
    if any(d is not None and ended_before(d, now) for d in (died, dissolved)):
        derived = TenureStatus.ended
    elif start is not None and starts_after(start, now):
        derived = TenureStatus.unknown
    elif end is not None:
        ended = ended_before(end, now)
        derived = TenureStatus.ended if ended else TenureStatus.current
    elif term_end is not None and ended_before(term_end, now):
        derived = TenureStatus.ended
    return stored if derived == TenureStatus.unknown else derived
