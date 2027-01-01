"""Check the placed tenures against the articles again, and write them into cadre."""

import argparse
import csv
import datetime
import logging
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cadet import CadreClient, CadreError, PositionDetail, RecordRef, Tenure
from followthemoney import model
from httpx2 import Client
from pepkit import Cache
from pepkit.cadre.client import connect
from pepkit.cadre.facts import Facts, write_record
from pepkit.cadre.publish import Conflict, prepare_person
from pepkit.cadre.publish import Write as PersonWrite
from pepkit.keys import clean
from pepkit.llm import Check, Failure, Inference, Question, Task
from pepkit.parallel import parallel_map
from pepkit.wikidata import Item, MissingLink, WikidataClient
from pepkit.wikidata.people import long_gone
from pepkit.wikipedia import Article, WikipediaClient
from pydantic import BaseModel

from jobs.wikipedia_extract.country import Country, load
from jobs.wikipedia_extract.extract import JOINED, render, require_complete
from jobs.wikipedia_extract.seed import seed
from jobs.wikipedia_extract.select import read_articles

log = logging.getLogger("jobs.wikipedia_extract.publish")

# A stronger model than the one that read the articles.
VERIFY_MODEL = "anthropic:claude-opus-5-6"
PROMPT = Path(__file__).with_name("verify.md")
ORIGIN = "wikipedia_extract"
NAMESPACE = "wikipedia-tenure"
# cadre deletes the details of people beyond these.
YEARS_DEAD = 5
YEARS_OLD = 120
# cadre takes a tenure without an end for one that goes on. Articles go out of date, so
# not even one they call current is believed for longer than this.
YEARS_OPEN = 7
# Belonging to a ruling family, and roles in it, last for life unless something ends them.
FAMILY_TYPES = {"royal_household.member", "royal_household.senior_member"}
QUOTE_LENGTH = 200
NOTE_LENGTH = 2000
PERSON_FACTS = {
    "name",
    "gender",
    "birthDate",
    "deathDate",
    "birthPlace",
    "citizenship",
    "country",
}
TENURE_FACTS = {"startDate", "endDate", "constituency", "role", "sourceUrl"}
REPORT = [
    "key",
    "title",
    "position_id",
    "position",
    "start",
    "end",
    "status",
    "decision",
    "tenure_id",
    "reason",
    "quote",
    "url",
]
Row = dict[str, str]


class Verdict(BaseModel):
    number: int
    supported: bool
    reason: str


class Verdicts(BaseModel):
    verdicts: list[Verdict]


@dataclass
class Term:
    """A tenure on its way into cadre, and what became of it."""

    row: Row
    position: PositionDetail
    decision: str = ""
    reason: str = ""
    tenure_id: int | None = None

    @property
    def start(self) -> str | None:
        return self.row["start"] or None

    @property
    def end(self) -> str | None:
        return self.row["end"] or None

    @property
    def ref(self) -> RecordRef:
        dates = [self.start or "", f"to-{self.end}" if self.end else ""]
        when = "-".join(filter(None, dates)) or "undated"
        key = f"{self.row['key']}-{self.position.id}-{when}"
        return RecordRef(namespace=NAMESPACE, key=key)

    def skip(self, reason: str) -> None:
        self.decision, self.reason = "skip", reason


@dataclass
class Person:
    """Someone with tenures to write, and what was read about them."""

    item: Item
    articles: list[Article]
    facts: list[Row] = field(default_factory=list)
    terms: list[Term] = field(default_factory=list)


@dataclass(frozen=True)
class Span:
    """The dates of a tenure, for telling whether two are one."""

    start: str | None
    end: str | None
    id: int | None = None
    refs: frozenset[tuple[str, str]] = frozenset()

    @classmethod
    def of(cls, tenure: Tenure) -> "Span":
        return cls(
            tenure.start_date or tenure.term_start,
            tenure.end_date or tenure.term_end,
            tenure.id,
            frozenset((r.namespace, r.key) for r in tenure.records),
        )

    def matches(self, other: "Span") -> bool:
        """Tell whether no date contradicts and the starts or the ends share a year."""
        pairs = [(self.start, other.start), (self.end, other.end)]
        both = [(a, b) for a, b in pairs if a and b]
        return bool(both) and all(a.startswith(b) or b.startswith(a) for a, b in both)

    def overlaps(self, other: "Span") -> bool:
        """Tell whether they share time. One that ends in the year the other starts doesn't."""
        return _day(self.start, "0001") < _day(other.end, "9999") and _day(
            other.start, "0001"
        ) < _day(self.end, "9999")


def _day(value: str | None, missing: str) -> str:
    return ((value or missing) + "-01-01")[:10]


def verification(model_name: str) -> Task[Verdicts]:
    prompt = PROMPT.read_text(encoding="utf-8")
    return Task("wikipedia_verify", prompt, Verdicts, model_name)


def _judged(size: int) -> Check[Verdicts]:
    def check(output: Verdicts) -> str | None:
        if sorted(v.number for v in output.verdicts) != list(range(1, size + 1)):
            return f"Give exactly one verdict for each number from 1 to {size}"
        return None

    return check


def _listed(number: int, term: Term) -> str:
    row, office = term.row, term.position
    lines = [
        f"{number}. As read: {row['title']}",
        f"   Office in the database: {office.label}",
        f"   Body: {row['body'] or 'none'}",
        f"   Constituency: {row['constituency'] or 'not given'}",
        f"   Start: {row['start'] or 'not given'}, end: {row['end'] or 'not given'}",
        f"   Status: {row['status']}{', acting' if row['acting'] == 'True' else ''}",
    ]
    return "\n".join(lines)


def verify(
    llm: Inference, task: Task[Verdicts], country: Country, people: Iterable[Person]
) -> None:
    """Take out the tenures that a second reading of the articles doesn't bear out."""
    asked = {}
    questions = []
    for person in people:
        terms = [t for t in person.terms if not t.decision]
        if not terms:
            continue
        asked[person.item.qid] = terms
        listed = "\n".join(_listed(n, t) for n, t in enumerate(terms, 1))
        prompt = f"{render(country, person.articles)}\n\n# Terms to judge\n\n{listed}"
        questions.append(Question(person.item.qid, prompt, _judged(len(terms))))
    for answer in llm.ask_all(task, questions):
        terms = asked[answer.id]
        if isinstance(answer, Failure):
            for term in terms:
                term.skip(f"not verified: {answer.error}")
            continue
        for verdict in answer.output.verdicts:
            if not verdict.supported:
                terms[verdict.number - 1].skip(f"not supported: {verdict.reason}")


def reconcile(terms: Iterable[Term], stored: Iterable[Tenure]) -> dict[int, RecordRef]:
    """Decide which tenures are new, and which one in cadre each of the others is.

    Returns the record to write each under, by its place in `terms`. What can't be told
    apart from something cadre holds is left out.
    """
    held: dict[int, list[Span]] = defaultdict(list)
    for tenure in stored:
        if tenure.position_id is not None:
            held[tenure.position_id].append(Span.of(tenure))
    refs: dict[int, RecordRef] = {}
    order = [(n, t) for n, t in enumerate(terms) if not t.decision]
    # The most precise first: what repeats them more loosely is then left out.
    order.sort(
        key=lambda p: (
            -len((p[1].start or "") + (p[1].end or "")),
            p[1].row["status"] != "current",
        )
    )
    for n, term in order:
        spans = held[term.position.id]
        own = Span(term.start, term.end)
        ref = term.ref
        same = [s for s in spans if (ref.namespace, ref.key) in s.refs]
        dated = bool(term.start or term.end)
        if not same and not dated:
            if term.row["status"] != "current":
                term.skip("no dates, and not said to be current")
                continue
            if spans:
                term.skip("no dates, and cadre has a term in this office")
                continue
        matches = same or [s for s in spans if own.matches(s)]
        if len(matches) > 1:
            term.skip("matches several terms")
            continue
        if not matches and dated and any(own.overlaps(s) for s in spans):
            term.skip("overlaps a term with other dates")
            continue
        if matches:
            (match,) = matches
            if match.id is None:
                term.skip("repeats another term of the articles")
                continue
            mine = sorted(k for ns, k in match.refs if ns == NAMESPACE)
            term.decision, term.tenure_id = "update", match.id
            refs[n] = RecordRef(namespace=NAMESPACE, key=mine[0]) if mine else ref
            spans.remove(match)
        else:
            term.decision = "create"
            refs[n] = ref
        spans.append(own)
    return refs


def _fact(value: str, row: Row, **more: Any) -> dict[str, Any]:
    quote = " ".join(row["quote"].split())[:QUOTE_LENGTH]
    return {
        "value": value,
        "original_value": quote or value,
        "lang": None,
        "source_url": row["url"],
        "rank": "web",
        "origin": ORIGIN,
        **more,
    }


def person_facts(rows: Iterable[Row], wikidata: Facts) -> Facts:
    """Collect what the articles add to a person's Wikidata item.

    A value the item has too stays Wikidata's: cadre keeps it once for a record.
    """
    schema = model["Person"]
    facts: Facts = {}
    for row in rows:
        prop = row["property"]
        if row["problem"] or prop not in PERSON_FACTS:
            continue
        value = schema.properties[prop].type.clean(row["value"])
        if not value:
            continue
        known = [f["value"] for f in [*wikidata.get(prop, []), *facts.get(prop, [])]]
        if prop == "name":
            known += [f["value"] for f in wikidata.get("alias", [])]
            if clean(value) in {clean(k) for k in known}:
                continue
        elif known and prop in ("gender", "birthPlace"):
            # Both name one thing, in words that seldom agree.
            continue
        if any(k.startswith(value) for k in known):
            # The same, or a less precise date.
            continue
        facts.setdefault(prop, []).append(
            _fact(value, row, original_value=row["value"])
        )
    return facts


def tenure_data(term: Term, note: str) -> dict[str, Any]:
    row = term.row
    acting = " (acting)" if row["acting"] == "True" else ""
    values = {
        "startDate": row["start"],
        "endDate": row["end"],
        "constituency": row["constituency"],
        "role": row["title"] + acting,
        "sourceUrl": row["url"],
    }
    quotes = "\n".join(f"Quote: {q}" for q in row["quote"].split(JOINED))
    return {
        "facts": {p: [_fact(v, row)] for p, v in values.items() if v},
        "audit": {"note": f"{note}\n{quotes}"[:NOTE_LENGTH]},
    }


def publish_person(
    client: CadreClient,
    wd: WikidataClient,
    author: int,
    person: Person,
    note: str,
    write: bool,
) -> None:
    """Write one person and the tenures that hold up, or only decide about them."""
    terms = person.terms
    if all(t.decision for t in terms):
        return
    try:
        record = prepare_person(client, wd, person.item)
    except (Conflict, MissingLink) as exc:
        _refuse(terms, str(exc))
        return
    stored = list(client.all_tenures(person=record.existing)) if record.existing else []
    refs = reconcile(terms, stored)
    if not refs or not write:
        return
    try:
        _send_person(client, author, person, record)
    except CadreError as exc:
        if exc.status not in (400, 409):
            raise
        _refuse(terms, exc.detail)
        return
    for n, ref in refs.items():
        term = terms[n]
        data = tenure_data(term, note)
        if term.row["status"] != "unknown":
            # Counts where the dates don't tell, as for a term that has no end yet.
            data["status"] = term.row["status"]
        if term.tenure_id is not None:
            held = client.get_tenure(term.tenure_id).records[0]
            data["same_as"] = [RecordRef(namespace=held.namespace, key=held.key)]
        data |= {
            "person": record.ref,
            "position": RecordRef(namespace="ep", key=str(term.position.id)),
        }
        try:
            response, _ = write_record(
                client, author, "tenures", ref, data, TENURE_FACTS, ORIGIN
            )
            term.tenure_id = int(response.json()["id"])
        except CadreError as exc:
            if exc.status not in (400, 409):
                raise
            term.skip(exc.detail)


def _send_person(
    client: CadreClient, author: int, person: Person, record: PersonWrite
) -> None:
    record.send(client, author, "persons")
    facts = person_facts(person.facts, record.data["facts"])
    write_record(
        client, author, "persons", record.ref, {"facts": facts}, PERSON_FACTS, ORIGIN
    )


def _refuse(terms: Iterable[Term], reason: str) -> None:
    for term in terms:
        if not term.decision:
            term.skip(reason)


def is_gone(person: Person, today: datetime.date) -> bool:
    """Tell whether cadre would delete the person's details, by item or article."""
    if long_gone(person.item, today, after_death=YEARS_DEAD, after_birth=YEARS_OLD):
        return True
    deaths = [
        int(f["value"][:4])
        for f in person.facts
        if f["property"] == "deathDate" and not f["problem"]
    ]
    return bool(deaths) and max(deaths) < today.year - YEARS_DEAD


def is_stale(term: Term, today: datetime.date, others: Iterable[Term] = ()) -> bool:
    """Tell whether a term without an end began too long ago to still be going on.

    Roles in a ruling family are for life. So is being head of state for someone whose
    `others`, the terms of the same person, show them to be senior in such a family.
    """
    if term.end or not term.start:
        return False
    if term.row["status"] != "ended":
        kind = term.position.position_type_code
        if kind in FAMILY_TYPES:
            return False
        if kind == "head_of_state" and any(_is_senior_royal(t) for t in others):
            return False
    return _day(term.start, "") < f"{today.year - YEARS_OPEN}-{today:%m-%d}"


def _is_senior_royal(term: Term) -> bool:
    kind = term.position.position_type_code
    over = term.end or term.row["status"] == "ended"
    return kind == "royal_household.senior_member" and not over


def _read(path: Path) -> list[Row]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def gather(
    folder: Path,
    country: Country,
    wiki: WikipediaClient,
    wd: WikidataClient,
    client: CadreClient,
) -> list[Person]:
    """Put together the people whose tenures have a position in cadre.

    Someone without a Wikidata item is left out: nothing else tells who they are.
    """
    placed = [r for r in _read(folder / "placed.csv") if r["position_id"]]
    ids = sorted({int(r["position_id"]) for r in placed})
    positions = dict(zip(ids, parallel_map(client.get_position, ids), strict=True))
    candidates = {p.key: p for p in seed(country, wiki, wd) if p.qid}
    items = wd.fetch_items({r["key"] for r in placed} & candidates.keys())
    people: dict[str, Person] = {}
    for row in placed:
        key = row["key"]
        if key not in items:
            continue
        if key not in people:
            item = items[key]
            articles = read_articles(wiki, country, candidates[key], item)
            people[key] = Person(item, articles)
        people[key].terms.append(Term(row, positions[int(row["position_id"])]))
    for fact in _read(folder / "facts.csv"):
        if fact["key"] in people:
            people[fact["key"]].facts.append(fact)
    return list(people.values())


def write_report(path: Path, people: Iterable[Person]) -> Counter[str]:
    counts: Counter[str] = Counter()
    with path.open("w", encoding="utf-8", newline="") as fh:
        out = csv.DictWriter(fh, REPORT, extrasaction="ignore")
        out.writeheader()
        for person in people:
            for term in person.terms:
                counts[f"{term.decision}: {term.reason.partition(':')[0]}"] += 1
                decided = {
                    "position": term.position.label,
                    "decision": term.decision,
                    "reason": term.reason,
                    "tenure_id": term.tenure_id,
                }
                out.writerow(term.row | decided)
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("country", help="Territory code of a country file")
    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help="Directory with the reports of `place --write`; the new one goes there too",
    )
    parser.add_argument("--write", action="store_true", help="Write to cadre")
    parser.add_argument("--model", default=VERIFY_MODEL)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    country = load(args.country)
    require_complete(args.input)
    today = datetime.datetime.now(datetime.UTC).date()
    task = verification(args.model)
    with (
        Cache() as cache,
        Client(timeout=80) as http,
        Inference(cache) as llm,
        connect() as client,
    ):
        wd = WikidataClient(cache, http)
        people = gather(args.input, country, WikipediaClient(cache, http), wd, client)
        for person in people:
            if is_gone(person, today):
                _refuse(person.terms, "died or was born too long ago")
            _refuse(
                [t for t in person.terms if is_stale(t, today, person.terms)],
                "no end, and began too long ago to be sure it goes on",
            )
        verify(llm, task, country, people)
        author = client.get("me").json()["id"]

        def publish(person: Person) -> None:
            publish_person(client, wd, author, person, task.note, args.write)

        for _ in parallel_map(publish, people):
            pass
    counts = write_report(args.input / "published.csv", people)
    written = sum(any(t.decision != "skip" for t in p.terms) for p in people)
    log.info(
        "%s: %d people, %d with tenures to write", args.country, len(people), written
    )
    for kind, count in sorted(counts.items()):
        log.info("%5d %s", count, kind)


if __name__ == "__main__":
    main()
