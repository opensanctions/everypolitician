"""Read Wikidata statements and items from the entity JSON the API returns."""

import datetime
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from followthemoney.types import registry
from rigour.ids.wikidata import is_qid
from rigour.urls import clean_url

from pepkit.wikidata.dates import WikiDate


@dataclass(frozen=True)
class Snak:
    """Read one value of a statement, qualifier or reference."""

    data: dict[str, Any]

    @property
    def prop(self) -> str | None:
        prop = self.data.get("property")
        return prop if isinstance(prop, str) else None

    @property
    def snaktype(self) -> str:
        """Distinguish a value from an explicit `novalue` or unknown `somevalue`."""
        return str(self.data.get("snaktype", "value"))

    @property
    def value(self) -> Any:
        return self.data.get("datavalue", {}).get("value")

    @property
    def qid(self) -> str | None:
        value = self.value
        qid = value.get("id") if isinstance(value, dict) else None
        return qid if isinstance(qid, str) and is_qid(qid) else None

    @property
    def date(self) -> WikiDate | None:
        return WikiDate.parse(self.value)

    @property
    def time(self) -> str | None:
        """Keep the precision stated by Wikidata for Gregorian calendar dates."""
        day = self.date
        return day.text if day is not None else None

    @property
    def text(self) -> str | None:
        value = self.value
        return value if isinstance(value, str) else None

    @property
    def monolingual(self) -> tuple[str, str] | None:
        """Return the language and text of a name such as an official name."""
        value = self.value
        if not isinstance(value, dict):
            return None
        lang, text = value.get("language"), value.get("text")
        if isinstance(lang, str) and isinstance(text, str):
            return lang, text
        return None

    @property
    def quantity(self) -> Decimal | None:
        value = self.value
        if not isinstance(value, dict):
            return None
        try:
            amount = Decimal(str(value.get("amount")))
        except InvalidOperation:
            return None
        return amount if amount.is_finite() else None


@dataclass(frozen=True)
class Reference:
    """Read the source a statement cites."""

    data: dict[str, Any]

    def snaks(self, prop: str) -> list[Snak]:
        return [Snak(row) for row in self.data.get("snaks", {}).get(prop, [])]

    @property
    def urls(self) -> Iterator[str]:
        """Yield the web citations (P854) that are valid HTTP URLs."""
        for snak in self.snaks("P854"):
            if (value := snak.text) is None:
                continue
            url = value.strip()
            if url.lower().startswith(("http://", "https://")) and clean_url(url):
                yield url


@dataclass(frozen=True)
class Claim:
    """Keep the original statement available for qualifiers and references."""

    data: dict[str, Any]

    @property
    def mainsnak(self) -> Snak:
        return Snak(self.data.get("mainsnak", {}))

    @property
    def statement_id(self) -> str | None:
        """Identify the same statement across corrections to its value or qualifiers."""
        key = self.data.get("id")
        return key if isinstance(key, str) and key else None

    @property
    def rank(self) -> str:
        return str(self.data["rank"])

    @property
    def value(self) -> Any:
        return self.mainsnak.value

    @property
    def qid(self) -> str | None:
        return self.mainsnak.qid

    @property
    def date(self) -> WikiDate | None:
        return self.mainsnak.date

    @property
    def time(self) -> str | None:
        """Keep the precision stated by Wikidata for Gregorian calendar dates."""
        return self.mainsnak.time

    @property
    def text(self) -> str | None:
        return self.mainsnak.text

    @property
    def monolingual(self) -> tuple[str, str] | None:
        return self.mainsnak.monolingual

    @property
    def quantity(self) -> Decimal | None:
        return self.mainsnak.quantity

    def qualifiers(self, prop: str) -> list[Snak]:
        return [Snak(row) for row in self.data.get("qualifiers", {}).get(prop, [])]

    def qualified(self, *props: str) -> bool:
        """Check whether any of the properties qualifies this statement."""
        return any(self.qualifiers(prop) for prop in props)

    def dates(self, prop: str) -> Iterator[str]:
        """Read the dates qualifying a statement at their original precision."""
        for snak in self.qualifiers(prop):
            if (value := snak.time) is not None:
                yield value

    def qualifier_qids(self, prop: str) -> Iterator[str]:
        """Follow item links that qualify this statement."""
        for snak in self.qualifiers(prop):
            if (qid := snak.qid) is not None:
                yield qid

    @property
    def references(self) -> list[Reference]:
        return [Reference(row) for row in self.data.get("references", [])]

    @property
    def reference_urls(self) -> list[str]:
        """Return every web citation once, in Wikidata's reference order."""
        return list(dict.fromkeys(url for ref in self.references for url in ref.urls))

    @property
    def reference_url(self) -> str | None:
        """Return the first web citation in Wikidata's reference order."""
        return next(iter(self.reference_urls), None)

    def current(self, today: datetime.date) -> bool:
        """Exclude assertions with an elapsed end or a future start."""
        day = today.isoformat()
        return (
            self.rank != "deprecated"
            and all(s <= day[: len(s)] for s in self.dates("P580"))
            and all(e >= day[: len(e)] for e in self.dates("P582"))
        )


def statement_key(claim: Claim) -> str | None:
    """Keep a term's record key stable when Wikidata corrects its dates."""
    owner, _, suffix = (claim.statement_id or "").partition("$")
    # Older GUIDs can start with a lowercase q. Keep the opaque suffix intact.
    owner = owner.upper()
    key = f"{owner}-{suffix}"
    if not is_qid(owner) or not suffix or not registry.entity.validate(key):
        return None
    return key


@dataclass(frozen=True)
class Item:
    """Read an entity in the context of the QID a source supplied."""

    requested: str
    data: dict[str, Any]

    @property
    def qid(self) -> str:
        """Return the canonical QID, which may differ after a Wikidata merge."""
        return str(self.data["id"])

    @property
    def revision_url(self) -> str:
        """Cite the exact version of the item that supplied a fact."""
        return f"https://www.wikidata.org/wiki/{self.qid}?oldid={self.revision}"

    @property
    def revision(self) -> int:
        return int(self.data["lastrevid"])

    @property
    def labels(self) -> Iterator[tuple[str, str]]:
        for label in self.data["labels"].values():
            yield label["language"], label["value"]

    @property
    def aliases(self) -> Iterator[tuple[str, str]]:
        for aliases in self.data["aliases"].values():
            for alias in aliases:
                yield alias["language"], alias["value"]

    @property
    def descriptions(self) -> Iterator[tuple[str, str]]:
        for description in self.data["descriptions"].values():
            yield description["language"], description["value"]

    def claims(self, prop: str) -> list[Claim]:
        """Return all statements, including deprecated ones, for inspection."""
        return [Claim(row) for row in self.data["claims"].get(prop, [])]

    def best(self, prop: str) -> list[Claim]:
        """Use normal statements only when no preferred statement exists."""
        claims = self.claims(prop)
        return [c for c in claims if c.rank == "preferred"] or [
            c for c in claims if c.rank == "normal"
        ]

    def qids(self, prop: str) -> Iterator[str]:
        """Follow item links at the best rank."""
        for claim in self.best(prop):
            if (qid := claim.qid) is not None:
                yield qid

    def current_qids(self, prop: str, today: datetime.date) -> set[str]:
        """Include all current links even when another link is preferred."""
        return {key for c in self.claims(prop) if c.current(today) and (key := c.qid)}

    def population(self) -> tuple[int | None, str | None]:
        """Return the most recent population at best rank and its observation date."""
        observations: list[tuple[str, int]] = []
        for claim in self.best("P1082"):
            amount = claim.quantity
            if (
                amount is not None
                and amount >= 0
                and amount == amount.to_integral_value()
            ):
                observations.append((max(claim.dates("P585"), default=""), int(amount)))
        if not observations:
            return None, None
        latest = max(day for day, _ in observations)
        amounts = {n for day, n in observations if day == latest}
        return (amounts.pop() if len(amounts) == 1 else None), latest or None
