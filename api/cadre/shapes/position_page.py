"""Wire shapes of position pages."""

from datetime import datetime

from pydantic import Field

from cadre.model import PageStatus
from cadre.shapes.common import WriteModel


class PositionPageWrite(WriteModel):
    """A URL that may describe a position, holders included.

    Pages are the queue of an agentic workflow that reads them for holders. A change
    by page ID may replace the URL but not clear it.
    """

    REQUIRED = frozenset({"url"})

    url: str | None = Field(
        default=None,
        examples=["https://de.wikipedia.org/wiki/Bundeskanzler"],
    )
    status: PageStatus | None = PageStatus.candidate
    method: str | None = Field(
        default=None,
        examples=["wikipedia reference"],
        description="How the URL was found.",
    )
    read_at: datetime | None = None


class PositionPageCreate(PositionPageWrite):
    """A new page of a position, which needs its URL."""

    url: str = Field(examples=["https://de.wikipedia.org/wiki/Bundeskanzler"])
