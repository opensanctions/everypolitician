"""Ask a model what a person's articles say, and keep only what they can be quoted on."""

import csv
import datetime
import re
import unicodedata
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal

from pepkit.llm import Answer, Failure, Inference, Question, Task
from pepkit.wikipedia import Article
from pydantic import BaseModel, Field
from pydantic_ai.settings import ModelSettings

from jobs.wikipedia_extract.country import Country
from jobs.wikipedia_extract.seed import Candidate, plain_name
from jobs.wikipedia_extract.select import MAX_AGE, first_year

DEFAULT_MODEL = "anthropic:claude-sonnet-5-6"
PROMPT = Path(__file__).with_name("extract.md")
# Room for a career of several dozen offices, each with its quotes.
SETTINGS = ModelSettings(max_tokens=16_000)

# Between the quotes of one value in a report.
JOINED = " […] "
# Names, in a directory of reports, the people whose answers are still in a batch.
WAITING = "waiting.txt"
# As the prompt has the model write it.
UNION = "European Union"

PartialDate = Annotated[str, Field(pattern=r"^\d{4}(-\d{2}(-\d{2})?)?$")]


class Name(BaseModel):
    """A form of the name. It is its own quote."""

    value: str
    lang: str


class Stated(BaseModel):
    value: str
    quotes: list[str] = Field(min_length=1)


class Gender(Stated):
    value: Literal["male", "female", "other"]


class Dated(Stated):
    value: PartialDate


# cadre's body types, but for `government`: a ministry, a cabinet or a town hall says no
# more than the office and its territory do, so there is no type to give it.
BodyType = Literal[
    "legislature",
    "court",
    "prosecution",
    "audit_office",
    "central_bank",
    "regulator",
    "agency",
    "advisory_body",
    "armed_forces",
    "security_service",
    "soe",
    "company",
    "party",
    "diplomatic_mission",
    "io",
    "sports",
    "education",
    "professional_body",
    "royal_household",
    "religious",
    "public_media",
    "private_media",
    "union",
    "ngo",
]


class Body(BaseModel):
    """An institution in its own right that an office is part of."""

    name: str
    type: BodyType
    territory: str | None


class Tenure(BaseModel):
    """One period in one office, in the words of the article."""

    title: str
    # The place that entrusts the office: for an ambassador, the sending state.
    territory: str | None
    body: Body | None
    constituency: str | None
    start: PartialDate | None
    end: PartialDate | None
    status: Literal["current", "ended", "unknown"]
    acting: bool
    quotes: list[str] = Field(min_length=1)


class Extraction(BaseModel):
    """What the articles about one person say."""

    is_person: bool
    names: list[Name]
    gender: Gender | None
    birth_date: list[Dated]
    death_date: list[Dated]
    birth_place: list[Stated]
    # Stated in words. A nationality adjective only makes a `country`.
    citizenship: list[Stated]
    # Linked to it, by description or by the institutions they serve.
    country: list[Stated]
    tenures: list[Tenure]


@dataclass(frozen=True)
class Finding[T]:
    """A value the model gave, the article it came from, and why it can't be used."""

    value: T
    source: Article | None
    problem: str | None = None


@dataclass(frozen=True)
class Held:
    """A tenure that passed the checks, and whose it is."""

    key: str
    tenure: Tenure
    url: str = ""


def note_waiting(directory: Path, keys: list[str]) -> None:
    """Record whom an extraction still waits for, or that it is complete."""
    path = directory / WAITING
    path.unlink(missing_ok=True)
    if keys:
        path.write_text("\n".join(sorted(keys)) + "\n", encoding="utf-8")


def require_complete(directory: Path) -> None:
    """Stop a later step whose input lacks people that are still in a batch."""
    path = directory / WAITING
    if path.exists():
        count = len(path.read_text(encoding="utf-8").splitlines())
        raise SystemExit(
            f"{count} people still wait in a batch, see {path}. "
            "Run the extraction again to collect their answers."
        )


def read_tenures(path: Path) -> list[Held]:
    """Read back the usable tenures of an extraction's report."""
    with path.open(encoding="utf-8", newline="") as fh:
        return [_held(row) for row in csv.DictReader(fh) if not row["problem"]]


def _held(row: dict[str, str]) -> Held:
    values: dict[str, Any] = {
        f: row[f] or None for f in Tenure.model_fields if f in row
    }
    if row["body"]:
        values["body"] = {
            "name": row["body"],
            "type": row["body_type"],
            "territory": row["body_territory"] or None,
        }
    values["quotes"] = row["quote"].split(JOINED)
    return Held(row["key"], Tenure.model_validate(values), row["url"])


def extraction(model: str = DEFAULT_MODEL) -> Task[Extraction]:
    """Describe the reading of a person's articles, by a pydantic_ai model name."""
    prompt = PROMPT.read_text(encoding="utf-8")
    return Task("wikipedia_extract", prompt, Extraction, model, SETTINGS)


def render(country: Country, articles: Iterable[Article]) -> str:
    """Write out what the model reads.

    It leaves out the sweep's hints, which would suggest answers, and what cadre holds,
    so that an answer stays good when either changes.
    """
    parts = []
    if country.notes:
        parts.append(f"# Notes about the country\n\n{country.notes.strip()}")
    for a in articles:
        parts.append(f"# Article: {a.title} ({a.lang}.wikipedia.org)\n\n{a.text}")
    return "\n\n".join(parts)


def extract(
    llm: Inference,
    task: Task[Extraction],
    country: Country,
    people: Iterable[tuple[Candidate, list[Article]]],
) -> Iterator[Answer[Extraction] | Failure]:
    """Ask about each person; the answers carry their key."""
    questions = [Question[Extraction](p.key, render(country, a)) for p, a in people]
    return llm.ask_all(task, questions)


def is_past(output: Extraction, first: int) -> bool:
    """Tell whether the articles show someone to have lived before the `first` year.

    Wikidata's dates miss some, above all the historical ones it holds in the Julian
    calendar. Someone without any dates is not past.
    """
    deaths = [int(d.value[:4]) for d in output.death_date]
    if deaths and max(deaths) < first:
        return True
    dates = [d.value for d in output.birth_date]
    dates += [d for t in output.tenures for d in (t.start, t.end) if d]
    current = any(t.status == "current" for t in output.tenures)
    years = [int(d[:4]) for d in dates]
    return bool(years) and not current and max(years) < first - MAX_AGE


def fold(text: str) -> str:
    """Drop the differences that copying a passage introduces, and nothing else."""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"[‘’ʼ`´]", "'", text)
    text = re.sub(r"[“”„«»]", '"', text)
    text = re.sub(r"[‐‑‒–—−]", "-", text)
    return " ".join(text.split())


def find_source(quotes: Iterable[str], articles: Iterable[Article]) -> Article | None:
    """Return the article that holds the first quote, if all quotes are in some article."""
    texts = [(a, fold(a.text)) for a in articles]
    sources = [
        next((a for a, text in texts if fold(q) and fold(q) in text), None)
        for q in quotes
    ]
    return sources[0] if sources and None not in sources else None


def _shows_year(date: str, quotes: Iterable[str]) -> bool:
    """Look for the year in full, or shortened as in 2017-22."""
    year = date[:4]
    short = rf"\d{{4}}\s?[-/]\s?{year[2:]}(?!\d)"
    return any(year in (q := fold(quote)) or re.search(short, q) for quote in quotes)


def check_stated[T: Stated](
    values: Iterable[T], articles: list[Article]
) -> Iterator[Finding[T]]:
    """Judge whether the articles support each value."""
    for value in values:
        source = find_source(value.quotes, articles)
        problem = None
        if source is None:
            problem = "quote not found"
        elif isinstance(value, Dated) and not _shows_year(value.value, value.quotes):
            problem = "year not in quote"
        yield Finding(value, source, problem)


def check_names(
    names: Iterable[Name], articles: list[Article]
) -> Iterator[Finding[Name]]:
    """Judge whether each name is printed in an article, and give it without brackets."""
    seen = set()
    for name in names:
        plain = name.model_copy(update={"value": plain_name(name.value)})
        if (plain.value, plain.lang) in seen:
            continue
        seen.add((plain.value, plain.lang))
        # The model may have the brackets from the page title, which the text lacks.
        source = find_source([name.value], articles) or find_source(
            [plain.value], articles
        )
        yield Finding(plain, source, None if source else "name not found")


def check_tenures(
    tenures: Iterable[Tenure],
    articles: list[Article],
    country: Country,
    today: datetime.date,
) -> Iterator[Finding[Tenure]]:
    """Judge whether the articles support each tenure and its dates.

    A body that only repeats a territory is taken out, and the tenure stands without it.
    An office in an institution of the European Union belongs to the Union, though the
    articles often name the country that a member of parliament stands for.
    """
    ignored = {fold(t) for t in country.ignore.titles}
    first = first_year(country, today)
    for t in tenures:
        if t.body and t.body.territory == UNION and t.territory != UNION:
            seat = t.constituency
            if t.body.type == "legislature":
                seat = seat or t.territory
            t = t.model_copy(update={"territory": UNION, "constituency": seat})
        # The United Nations are an organisation too, though a territory in cadre. The
        # European Union acts through its institutions.
        if t.body is not None and (t.body.type != "io" or t.body.name == UNION):
            places = {fold(p) for p in (t.territory, t.body.territory) if p}
            if fold(t.body.name) in places:
                t = t.model_copy(update={"body": None})
        source = find_source(t.quotes, articles)
        dates = [d for d in (t.start, t.end) if d]
        problem = None
        if source is None:
            problem = "quote not found"
        elif not all(_shows_year(d, t.quotes) for d in dates):
            problem = "year not in quote"
        elif t.start and t.end and t.end < t.start[: len(t.end)]:
            problem = "ends before it starts"
        elif t.end and int(t.end[:4]) < first:
            problem = "ended too long ago"
        elif fold(t.title) in ignored:
            problem = "ignored title"
        yield Finding(t, source, problem)
