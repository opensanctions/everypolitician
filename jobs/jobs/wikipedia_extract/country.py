"""The file that says where a country's office holders are found."""

from pathlib import Path
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, model_validator
from rigour.territories import get_territory
from yaml import safe_load

COUNTRIES = Path(__file__).with_name("data") / "countries"

# The code in a Wikipedia edition's address, such as `en` or `mt`.
Lang = Annotated[str, Field(pattern=r"^[a-z]{2,}(-[a-z]+)*$")]


class Strict(BaseModel):
    """Refuse keys the format doesn't have, so that a typo is not a silent default."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class CategoryEntry(Strict):
    """A category whose articles are about office holders."""

    category: str
    lang: Lang
    # Levels of subcategories to include. Prefer several narrow entries to a deep one.
    depth: int = Field(default=1, ge=0, le=4)
    # Subcategories to leave out, with everything below them.
    exclude: list[str] = []
    # What being listed here suggests about a person, in words for the model. A lead to
    # check against the article, never evidence.
    hint: str | None = None

    @property
    def name(self) -> str:
        return self.category


class ArticleEntry(Strict):
    """An article that links to office holders, for a body no category covers."""

    article: str
    lang: Lang
    hint: str | None = None

    @property
    def name(self) -> str:
        return self.article


type Entry = CategoryEntry | ArticleEntry


class Ignore(Strict):
    """Known traps of this country's articles."""

    # Titles that are never an office here.
    titles: list[str] = []
    # Why a person is left out, by QID.
    people: dict[Annotated[str, Field(pattern=r"^Q\d+$")], str] = {}


class Country(Strict):
    """What a person has learned about a country's coverage in Wikipedia.

    It holds what neither cadre nor the code can know. Territories, positions
    and their types belong in cadre, and errors any country could show in the code.
    """

    code: str
    # The editions to read a person's articles in, in order of preference. Sweep entries
    # that name no `lang` are in the first.
    languages: list[Lang] = Field(min_length=1)
    sweep: list[Entry] = Field(min_length=1)
    ignore: Ignore = Ignore()
    # Context for the models: how offices here differ from what they would expect.
    notes: str = ""

    @model_validator(mode="before")
    @classmethod
    def _default_lang(cls, data: Any) -> Any:
        match data:
            case {"languages": [first, *_], "sweep": [*entries]}:
                filled = [
                    {"lang": first, **e} if isinstance(e, dict) else e for e in entries
                ]
                return {**data, "sweep": filled}
        return data


def load(code: str, root: Path = COUNTRIES) -> Country:
    """Read the file of a territory by its rigour code."""
    path = root / f"{code}.yml"
    if get_territory(code) is None:
        raise ValueError(f"Not a rigour territory code: {code!r}")
    if not path.exists():
        raise FileNotFoundError(f"No country file for {code!r}: {path}")
    with path.open(encoding="utf-8") as fh:
        return Country.model_validate({"code": code, **safe_load(fh)})
