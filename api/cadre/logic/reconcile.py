"""The reconcile index: what a candidate lookup searches, and the lookup itself.

Each resource has an index table of its own, and one recipe ranks them all. A row holds the words of its resource, each once under the weight of the
strongest place it was found: a name, another name, a record key or a neighbour's
label. A query's words count by how rare they are among the resource's rows, so that
in "Mayor of Laon" it is "Laon" that decides. The resources differ only in where their
words come from.

A resource's write refreshes its own row; the `reprocess` sweep refreshes rows whose
resource or neighbours changed since they were indexed, and recounts the words. Text
is folded here, the same way on both sides, so Postgres only ever sees lower-case
ASCII words.
"""

import math
import re
from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable, Collection, Mapping, Sequence
from string import ascii_lowercase
from typing import Any, NamedTuple

from followthemoney.types import registry
from rigour.text.normalize import Normalize, normalize
from rigour.text.scripts import is_latin
from rigour.text.translit import maybe_ascii
from sqlalchemy import (
    Column,
    ColumnElement,
    Integer,
    RowMapping,
    Select,
    Table,
    Text,
    any_,
    case,
    cast,
    delete,
    func,
    literal,
    literal_column,
    or_,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, REAL, TSQUERY, TSVECTOR, insert
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite, NotFound
from cadre.keys import NAMESPACE_EP
from cadre.logic.coded import drop_index_row, noun
from cadre.logic.fact import fact_values, list_properties, record_join
from cadre.logic.record import person_record_join, position_record_join
from cadre.model import (
    INDEXES,
    PersonStatus,
    Rank,
    body_table,
    body_type_table,
    fact_table,
    metadata,
    person_table,
    position_table,
    position_type_table,
    record_table,
    tenure_table,
    territory_table,
    word_table,
)
from cadre.shapes.reconcile import CodedReconcileQuery, Match, ReconcileQuery

SWEEP_BATCH = 100
# A candidate linked to a neighbour the query names ranks this much higher. A factor,
# not a term, so a weak name match with the right neighbour does not outrank every
# strong name match.
ADJACENT_BOOST = 2.0
# How much a match counts by where the word stands in a row, in the order Postgres
# takes them: a neighbour's label, a record key, another name, a name.
WEIGHTS = (0.1, 0.2, 0.8, 1.0)
# How many rows may be ranked for a query without a territory, as counted by its words:
# the rarest words pick them, and the common ones only rank them.
CANDIDATES = 1000
# How much a match on a word one edit away from the query's counts.
MISSPELT = 0.5
# A word that no more rows than this use may be a misspelling, or another spelling.
RARE = 3
# How far a row whose label starts as the search does goes ahead, as it is typed.
STARTS_BOOST = 10.0
# Shorter words have too many others within one edit.
MIN_MISSPELT = 4
# The rarity of a word that has not been counted, about that of one in 100,000 rows.
UNKNOWN = 11.5
# How often a word is counted for a type at most: Postgres hardly tells more apart.
MOST_USES = 20
# The words a type keeps, most used first: the names of thirty thousand mayors are
# mostly places, and a tsvector holds at most a megabyte.
TYPE_WORDS = 5000
FOLD = Normalize.CASEFOLD | Normalize.NAME
TOKEN = re.compile(r"[^a-z0-9]+")
# Folding would glue the parts of a type code: `government.head` has two words.
SEPARATORS = str.maketrans("._", "  ")
# A shorter token from another script is a transliteration fragment, such as a
# leftover letter, and as a prefix it would match nearly every name.
MIN_TRANSLITERATED = 3
# The weights of each part of a row's text, from strongest to weakest.
Weighted = Mapping[str, Sequence[str]]
# The person properties naming a country the person is of, unlike a birth country or
# a loose link to one.
PERSON_COUNTRIES = ("nationality", "citizenship")


def fold(text: str) -> list[str]:
    """Reduce text to the lower-case ASCII tokens the index holds and queries match.

    Only the scripts rigour transliterates reliably (Latin, Cyrillic, Greek,
    Armenian, Georgian, Hangul) become tokens; a word in any other script, such as
    Han or Arabic, folds to nothing rather than to syllables that match everything.
    A word not in Latin script also drops its tokens shorter than three characters,
    while a Latin word keeps them, so `Li` and initials stay searchable.
    """
    folded = normalize(text.translate(SEPARATORS), FOLD)
    if folded is None:
        return []
    tokens: list[str] = []
    for word in folded.split():
        found = TOKEN.split(maybe_ascii(word, drop=True).lower())
        least = 1 if is_latin(word) else MIN_TRANSLITERATED
        tokens.extend(t for t in found if len(t) >= least)
    return tokens


def tsquery(terms: Sequence[str], match: Match) -> str:
    """Build the query text: every term a prefix, combined by `match`."""
    joiner = " & " if match == Match.all else " | "
    return joiner.join(f"{term}:*" for term in dict.fromkeys(terms))


def search(table: Table, text: str) -> ColumnElement[bool] | None:
    """Build a list filter keeping the resources whose index row matches every word.

    For the `q` of a list: it searches what reconcile searches, names in every
    language, record keys and neighbours' labels, but filters without ranking. A
    resource's write refreshes its own row, so only neighbours' labels may lag until
    the sweep. None when the text folds to no words, which filters nothing.
    """
    terms = fold(text)
    if not terms:
        return None
    index = INDEXES[table.name]
    query = func.to_tsquery("simple", tsquery(terms, Match.all))
    return (
        select(index.c.key)
        .where(index.c.key == table.c.id, index.c.words.op("@@")(query))
        .exists()
    )


def in_territories(territory_ids: Collection[int]) -> ColumnElement[bool]:
    """Build a list filter keeping the persons indexed with any of these territories.

    For the person list, since a person has no territory column of their own:
    their index row holds the territories of the positions they held, and the
    countries they are of, so a filter on Germany finds a German holding office in
    Brussels. Unlike a reconcile query, a row without territories never passes. The
    caller widens the territories along the hierarchy first. Tenure writes refresh
    their holder's row; a position moved to another territory reaches its holders'
    rows with the sweep.
    """
    index = INDEXES[person_table.name]
    wanted = sorted(set(territory_ids))
    return (
        select(index.c.key)
        .where(
            index.c.key == person_table.c.id,
            or_(
                index.c.territory_ids.overlap(wanted),
                index.c.country_ids.overlap(wanted),
            ),
        )
        .exists()
    )


def weigh(parts: Weighted) -> dict[str, str]:
    """Place each word of a row's texts once, under the strongest weight it has."""
    words: dict[str, str] = {}
    for weight in sorted(parts, reverse=True):
        words |= {word: f"1{weight}" for text in parts[weight] for word in fold(text)}
    return words


def adjacent_ref(resource: str, key: int | str) -> str:
    return f"{resource}:{key}"


async def upsert_row(
    conn: AsyncConnection,
    resource: str,
    key: int | str,
    words: Mapping[str, str],
    adjacent: Collection[str] = (),
    **scopes: Collection[int],
) -> None:
    """Write an index row; `scopes` are the territory columns the resource has."""
    index = INDEXES[resource]
    # Spelt out rather than parsed from text, so that a word's places say what we
    # mean them to. A folded word is letters and digits and needs no quoting.
    vector = " ".join(f"{word}:{places}" for word, places in words.items())
    values: dict[str, Any] = {
        "words": cast(cast(vector, Text), TSVECTOR),
        "adjacent": sorted(set(adjacent)),
        **{name: sorted(set(ids)) for name, ids in scopes.items()},
    }
    stmt = insert(index).values(key=key, **values)
    stmt = stmt.on_conflict_do_update(
        index_elements=[index.c.key],
        set_={
            **{name: stmt.excluded[name] for name in values},
            "indexed_at": func.now(),
        },
    )
    await conn.execute(stmt)


async def live_row(
    conn: AsyncConnection, table: Table, resource_id: int
) -> RowMapping | None:
    """Return the row of a record-addressed resource, or None if gone or merged away."""
    stmt = select(table).where(
        table.c.id == resource_id, table.c.merged_into_id.is_(None)
    )
    row = (await conn.execute(stmt)).one_or_none()
    return None if row is None else row._mapping


async def coded_row(
    conn: AsyncConnection, table: Table, code: str
) -> RowMapping | None:
    row = (await conn.execute(select(table).where(table.c.code == code))).one_or_none()
    return None if row is None else row._mapping


async def label_of(
    conn: AsyncConnection, table: Table, key: int | str | None
) -> list[str]:
    """Return the label of the row with the id or code, as a list of none or one."""
    if key is None:
        return []
    column = table.c.id if isinstance(key, int) else table.c.code
    label = await conn.scalar(select(table.c.label).where(column == key))
    return [] if label is None else [label]


async def record_keys(
    conn: AsyncConnection, resource: str, resource_id: int
) -> list[str]:
    """Return the keys of a resource's records, except its own serial id."""
    stmt = select(record_table.c.key).where(
        record_table.c.resource == resource,
        record_table.c.resource_id == resource_id,
        record_table.c.namespace != NAMESPACE_EP,
    )
    return list((await conn.scalars(stmt)).all())


class Names(NamedTuple):
    names: list[str]
    others: list[str]


def name_values(resource: str, facts: Mapping[str, Sequence[str]]) -> Names:
    """Split a resource's facts into its names and its other name-type values.

    Every name-type property of the resource's schemata counts (`alias`, `weakAlias`,
    `previousName`, `abbreviation`): a job may write any of them, and each is a name
    of the thing. Identifiers stay out, since the record keys already cover them.
    """
    names: list[str] = []
    others: list[str] = []
    for prop in name_properties(resource):
        found = facts.get(prop, [])
        (names if prop == "name" else others).extend(str(v) for v in found)
    return Names(names, others)


class Held(NamedTuple):
    position_id: int
    label: str
    territory_id: int


async def positions_held(conn: AsyncConnection, person_id: int) -> list[Held]:
    """List the live positions a person's live tenures name, whatever their status.

    A past holder is still a signal for reconciliation.
    """
    tenure, position = tenure_table, position_table
    persons = record_table.alias("persons")
    positions = record_table.alias("positions")
    stmt = (
        select(position.c.id, position.c.label, position.c.territory_id)
        .distinct()
        .select_from(
            tenure.join(persons, person_record_join(persons))
            .join(positions, position_record_join(positions))
            .join(position, position.c.id == positions.c.resource_id)
        )
        .where(
            persons.c.resource_id == person_id,
            tenure.c.merged_into_id.is_(None),
            position.c.merged_into_id.is_(None),
        )
        .order_by(position.c.id)
    )
    return [Held(*row) for row in await conn.execute(stmt)]


# A removed or suppressed person stays out even when a job has sent a name since
# the sweep deleted theirs. A restricted one stays in: with a dispute open, new
# data must still land on the right person.
INDEXABLE_PERSON_STATUSES = (
    PersonStatus.active,
    PersonStatus.pending,
    PersonStatus.restricted,
)


async def index_person(conn: AsyncConnection, person_id: int) -> None:
    """Refresh a person's index row, or drop it if the person is gone or merged away.

    Only a named person whose data cadre holds can be reconciled. Jobs can still
    reach everyone by their records.
    """
    resource = person_table.name
    row = await live_row(conn, person_table, person_id)
    if (
        row is None
        or row["label"] is None
        or row["status"] not in INDEXABLE_PERSON_STATUSES
    ):
        await drop_index_row(conn, resource, person_id)
        return
    facts = await fact_values(conn, resource, person_id)
    named = name_values(resource, facts)
    held = await positions_held(conn, person_id)
    parts = {
        "A": [row["label"], *named.names],
        "B": named.others,
        "C": await record_keys(conn, resource, person_id),
        "D": [h.label for h in held],
    }
    adjacent = [adjacent_ref(position_table.name, h.position_id) for h in held]
    codes = {str(v) for prop in PERSON_COUNTRIES for v in facts.get(prop, [])}
    codes |= await position_countries(conn, [h.position_id for h in held])
    await upsert_row(
        conn,
        resource,
        person_id,
        weigh(parts),
        adjacent,
        territory_ids=[h.territory_id for h in held],
        country_ids=await territories_of_codes(conn, codes),
    )


async def countries_of_persons(
    conn: AsyncConnection, person_ids: Collection[int]
) -> dict[int, list[int]]:
    """Return the countries each person's index row holds; a person without one has
    none, as a slimmed person."""
    if not person_ids:
        return {}
    index = INDEXES[person_table.name]
    stmt = select(index.c.key, index.c.country_ids).where(
        index.c.key.in_(sorted(person_ids)),
    )
    return {row.key: list(row.country_ids) for row in await conn.execute(stmt)}


async def position_countries(
    conn: AsyncConnection, position_ids: Collection[int]
) -> set[str]:
    """Return the country codes the positions' live, undeprecated facts give.

    A position's `country` is derived from its territory chain, so this is the
    country an office lies in, read without walking the chains again.
    """
    if not position_ids:
        return set()
    stmt = (
        select(fact_table.c.value)
        .select_from(fact_table.join(record_table, record_join()))
        .where(
            record_table.c.resource == position_table.name,
            record_table.c.resource_id.in_(sorted(position_ids)),
            fact_table.c.property == "country",
            fact_table.c.deleted_at.is_(None),
            fact_table.c.rank != Rank.deprecated.value,
        )
    )
    return set((await conn.scalars(stmt)).all())


async def territories_of_codes(
    conn: AsyncConnection, codes: Collection[str]
) -> list[int]:
    """Return the live territories with these codes; a code cadre lacks is dropped."""
    if not codes:
        return []
    stmt = select(territory_table.c.id).where(
        territory_table.c.code.in_(sorted(codes)),
        territory_table.c.merged_into_id.is_(None),
    )
    return list((await conn.scalars(stmt)).all())


async def index_position(conn: AsyncConnection, position_id: int) -> None:
    """Refresh a position's index row, or drop it if the position is gone or merged."""
    resource = position_table.name
    row = await live_row(conn, position_table, position_id)
    if row is None:
        await drop_index_row(conn, resource, position_id)
        return
    facts = await fact_values(conn, resource, position_id)
    named = name_values(resource, facts)
    body_id, type_code = row["body_id"], row["position_type_code"]
    parts = {
        "A": [row["label"], *named.names],
        "B": named.others,
        "C": await record_keys(conn, resource, position_id),
        "D": await label_of(conn, body_table, body_id)
        + await label_of(conn, position_type_table, type_code)
        + await label_of(conn, territory_table, row["receiving_territory_id"]),
    }
    adjacent: list[str] = []
    if body_id is not None:
        adjacent.append(adjacent_ref(body_table.name, body_id))
    if type_code is not None:
        adjacent.append(adjacent_ref(position_type_table.name, type_code))
    await upsert_row(
        conn,
        resource,
        position_id,
        weigh(parts),
        adjacent,
        territory_ids=[row["territory_id"]],
    )


async def index_body(conn: AsyncConnection, body_id: int) -> None:
    """Refresh a body's index row, or drop it if the body is gone or merged away."""
    resource = body_table.name
    row = await live_row(conn, body_table, body_id)
    if row is None:
        await drop_index_row(conn, resource, body_id)
        return
    facts = await fact_values(conn, resource, body_id)
    named = name_values(resource, facts)
    parent_id, type_code = row["parent_id"], row["body_type_code"]
    positions = select(position_table.c.id, position_table.c.label).where(
        position_table.c.body_id == body_id, position_table.c.merged_into_id.is_(None)
    )
    held = [(r.id, r.label) for r in await conn.execute(positions)]
    parts = {
        "A": [row["label"], *named.names],
        "B": named.others,
        "C": await record_keys(conn, resource, body_id),
        "D": await label_of(conn, body_table, parent_id)
        + await label_of(conn, body_type_table, type_code)
        + await label_of(conn, territory_table, row["receiving_territory_id"])
        + [label for _, label in held],
    }
    adjacent = [adjacent_ref(position_table.name, id) for id, _ in held]
    if parent_id is not None:
        adjacent.append(adjacent_ref(body_table.name, parent_id))
    if type_code is not None:
        adjacent.append(adjacent_ref(body_type_table.name, type_code))
    await upsert_row(
        conn,
        resource,
        body_id,
        weigh(parts),
        adjacent,
        territory_ids=[row["territory_id"]],
    )


async def index_territory(conn: AsyncConnection, territory_id: int) -> None:
    """Refresh a territory's index row, or drop it if the territory is merged away."""
    resource = territory_table.name
    row = await live_row(conn, territory_table, territory_id)
    if row is None:
        await drop_index_row(conn, resource, territory_id)
        return
    facts = await fact_values(conn, resource, territory_id)
    named = name_values(resource, facts)
    parent_id = row["parent_id"]
    codes = [] if row["code"] is None else [row["code"]]
    parts = {
        "A": [row["label"], *named.names],
        "B": codes + named.others,
        "C": await record_keys(conn, resource, territory_id),
        "D": await label_of(conn, territory_table, parent_id),
    }
    adjacent: list[str] = []
    if parent_id is not None:
        adjacent.append(adjacent_ref(resource, parent_id))
    await upsert_row(
        conn,
        resource,
        territory_id,
        weigh(parts),
        adjacent,
        territory_ids=[territory_id],
    )


async def index_coded(
    conn: AsyncConnection, table: Table, code: str, aligned: Column[str | None]
) -> None:
    """Refresh a type's row from its own texts and the names of what is aligned to it.

    Finding a type is a classification, so its words are those of its examples, each
    placed as often as they use it: a mayor's town says less about mayors than "mayor".
    """
    row = await coded_row(conn, table, code)
    if row is None:
        await drop_index_row(conn, table.name, code)
        return
    uses = await words_of_aligned(conn, aligned, code)
    for own in (row["label"], code, *row["examples"], row["description"] or ""):
        uses.update(set(fold(own)))
    words = {
        word: ",".join(f"{place}A" for place in range(1, min(count, MOST_USES) + 1))
        for word, count in uses.most_common(TYPE_WORDS)
    }
    await upsert_row(conn, table.name, code, words)


async def words_of_aligned(
    conn: AsyncConnection, aligned: Column[str | None], code: str
) -> Counter[str]:
    """Count the positions or bodies aligned to a type that use each word in a name.

    One with names in thirty languages counts once per word, like any other.
    """
    table = aligned.table
    live = (aligned == code, table.c.merged_into_id.is_(None))
    named = (
        select(table.c.id, fact_table.c.value)
        .select_from(
            table.join(
                record_table,
                (record_table.c.resource == table.name)
                & (record_table.c.resource_id == table.c.id),
            ).join(fact_table, record_join())
        )
        .where(
            *live,
            fact_table.c.property.in_(name_properties(table.name)),
            fact_table.c.deleted_at.is_(None),
            fact_table.c.rank != Rank.deprecated.value,
        )
    )
    words: defaultdict[int, set[str]] = defaultdict(set)
    for stmt in (select(table.c.id, table.c.label).where(*live), named):
        for id, value in await conn.execute(stmt):
            words[id].update(fold(value))
    return Counter(word for used in words.values() for word in used)


def name_properties(resource: str) -> list[str]:
    """List the properties of a resource that hold a name of it."""
    found = list_properties(resource)
    return [prop.name for prop in found if prop.type == registry.name]


async def index_body_type(conn: AsyncConnection, code: str) -> None:
    """Refresh a body type's index row, or drop it if the type is gone."""
    await index_coded(conn, body_type_table, code, body_table.c.body_type_code)


async def index_position_type(conn: AsyncConnection, code: str) -> None:
    """Refresh a position type's index row, or drop it if the type is gone."""
    aligned = position_table.c.position_type_code
    await index_coded(conn, position_type_table, code, aligned)


Key = int | str


class Hit(NamedTuple):
    key: Key
    score: float


class Term(NamedTuple):
    """A word to look for: how many rows use it, and how much a match on it counts."""

    word: str
    uses: int
    rarity: float


def starts(resource: str, name: str) -> ColumnElement[bool]:
    """Tell whether the label of an index row's resource starts with a name."""
    table = metadata.tables[resource]
    [address] = table.primary_key.columns
    begins = func.starts_with(func.lower(table.c.label), name.strip().lower())
    return select(begins).where(address == INDEXES[resource].c.key).scalar_subquery()


def misspellings(word: str) -> set[str]:
    """List every word one edit away: a letter dropped, swapped, replaced or added."""
    cuts = [(word[:i], word[i:]) for i in range(len(word) + 1)]
    return {
        *(a + b[1:] for a, b in cuts if b),
        *(a + b[1] + b[0] + b[2:] for a, b in cuts if len(b) > 1),
        *(a + c + b[1:] for a, b in cuts if b for c in ascii_lowercase),
        *(a + c + b for a, b in cuts for c in ascii_lowercase),
    } - {word}


async def weigh_terms(
    conn: AsyncConnection, resource: str, words: Collection[str]
) -> list[Term]:
    """Look up how rare the words are, and which others a rare one may stand for.

    A word written since the last count is unknown, as a misspelt one is, so it stays
    in the query beside its near neighbours, as rare as a word can be.
    """
    known = await counted(conn, resource, words)
    near = {
        word: misspellings(word)
        for word in words
        if len(word) >= MIN_MISSPELT and word.isalpha()
        if word not in known or known[word].uses <= RARE
    }
    others = await counted(conn, resource, set().union(*near.values()))
    terms = [known.get(word, Term(word, 1, UNKNOWN)) for word in words]
    terms += [
        others[other]._replace(rarity=others[other].rarity * MISSPELT)
        for options in near.values()
        for other in sorted(options & others.keys())
    ]
    return terms


async def counted(
    conn: AsyncConnection, resource: str, words: Collection[str]
) -> dict[str, Term]:
    """Return those of the words that some row of the resource uses.

    A word that every row uses has a rarity of about 0.
    """
    if not words:
        return {}
    table = word_table
    stmt = select(table.c.word, table.c.uses).where(
        table.c.resource == resource,
        table.c.word == any_(cast(["", *words], ARRAY(Text))),
    )
    uses = {row.word: row.uses for row in await conn.execute(stmt)}
    size = uses.pop("", 0)
    return {
        word: Term(word, n, math.log(1 + (size - n + 0.5) / (n + 0.5)))
        for word, n in uses.items()
    }


def rarest(terms: Sequence[Term]) -> list[str]:
    """Pick the words that find the rows to rank, the rarest first."""
    picked: list[str] = []
    rows = 0
    for term in sorted(terms, key=lambda t: (t.uses, t.word)):
        rows += term.uses
        if picked and rows > CANDIDATES:
            break
        picked.append(term.word)
    return picked


async def like_terms(
    conn: AsyncConnection, resource: str, key: Key
) -> tuple[list[str], list[str]]:
    """Return a row's own name words and its neighbours, to query for its doubles.

    Only the names (weights A and B) count: a record key is an identifier, not a
    name, and a neighbour's label is not the resource's own name.
    """
    index = INDEXES[resource]
    own = func.tsvector_to_array(
        func.ts_filter(index.c.words, literal_column("'{a,b}'"))
    )
    stmt = select(own, index.c.adjacent).where(index.c.key == key)
    row = (await conn.execute(stmt)).one_or_none()
    if row is None:
        return [], []
    return list(row[0]), list(row[1])


async def reconcile(
    conn: AsyncConnection,
    resource: str,
    names: Sequence[str],
    *,
    match: Match = Match.any,
    territory_ids: Collection[int] = (),
    adjacent: Collection[str] = (),
    like: Key | None = None,
    limit: int,
    offset: int,
) -> tuple[list[Hit], int]:
    """Rank the resources of one type against names and context; returns a page.

    With `any`, a row scores the rarity of the words it shares with the names, by the
    weight it has them under, and the total counts the rows that were ranked: those
    that share one of the rarer words. With `all`, for a search as it is typed, every
    word must start one of the row's; they then count alike, and a label that starts
    as the search does goes first. A given territory set is a hard filter that rows
    without territories pass. Neighbours in `adjacent` boost the rank. `like` adds a
    row's own names and neighbours to the query and leaves it out. Names in a script
    that folds to nothing match nothing.
    """
    index = INDEXES[resource]
    words = [word for name in names for word in fold(name)]
    refs = list(adjacent)
    conditions: list[ColumnElement[bool]] = []
    score: ColumnElement[float]
    if like is not None:
        own_words, own_refs = await like_terms(conn, resource, like)
        words += own_words
        refs += own_refs
        conditions.append(index.c.key != like)
    if not words and any(name.strip() for name in names):
        return [], 0
    if not words:
        msg = "Nothing to search for: give names, or a resource to find the likes of"
        raise InvalidWrite(msg, loc=("body", "names"))
    words = list(dict.fromkeys(words))
    weights = cast(list(WEIGHTS), ARRAY(REAL))
    if match == Match.all:
        wanted = tsquery(words, Match.all)
        either = func.to_tsquery("simple", tsquery(words, Match.any))
        score = func.ts_rank(weights, index.c.words, either)
        if names:
            score = score * case((starts(resource, names[0]), STARTS_BOOST), else_=1.0)
    else:
        terms = await weigh_terms(conn, resource, words)
        # Within a territory the common words may be all that a right answer shares.
        picks = [term.word for term in terms] if territory_ids else rarest(terms)
        wanted = " | ".join(picks)
        # In arrays, since a type may be alike to others by thousands of words.
        term = (
            func.unnest(
                cast([term.word for term in terms], ARRAY(TSQUERY)),
                cast([term.rarity for term in terms], ARRAY(REAL)),
            )
            .table_valued("word", "rarity", name="term")
            .render_derived()
        )
        rank = func.ts_rank(weights, index.c.words, term.c.word)
        score = select(func.sum(term.c.rarity * rank)).scalar_subquery()
    conditions.append(index.c.words.op("@@")(func.to_tsquery("simple", wanted)))
    if territory_ids:
        # A country has tens of thousands of territories below it. Postgres hashes such
        # a list only in a plan made for it, not in the generic one of a repeated query.
        await conn.execute(text("SET LOCAL plan_cache_mode = force_custom_plan"))
        scope = cast(sorted(set(territory_ids)), ARRAY(Integer))
        own = func.unnest(index.c.territory_ids).column_valued("own")
        conditions.append(
            or_(
                func.cardinality(index.c.territory_ids) == 0,
                select(own).where(own == any_(scope)).exists(),
            )
        )
    if refs:
        boosted = index.c.adjacent.overlap(sorted(set(refs)))
        score = score * case((boosted, ADJACENT_BOOST), else_=1.0)
    count = select(func.count()).select_from(index).where(*conditions)
    total = await conn.scalar(count)
    # A bare name is typed in full before the longer ones that contain it.
    ties = [func.length(index.c.words)] if match == Match.all else []
    scored = score.label("score")
    stmt = (
        select(index.c.key, scored)
        .where(*conditions)
        .order_by(scored.desc(), *ties, index.c.key)
        .limit(limit)
        .offset(offset)
    )
    hits = [Hit(row.key, float(row.score)) for row in await conn.execute(stmt)]
    return hits, total or 0


Scores = dict[Key, float]


async def reconcile_rows(
    conn: AsyncConnection,
    table: Table,
    query: ReconcileQuery,
    territory_ids: Collection[int],
    like: int | None,
) -> tuple[list[RowMapping], Scores, int]:
    """Run a query for a record-addressed resource and load the rows it ranks."""
    hits, total = await reconcile(
        conn,
        table.name,
        query.names,
        match=query.match,
        territory_ids=territory_ids,
        adjacent=query.adjacent,
        like=like,
        limit=query.limit,
        offset=query.offset,
    )
    rows = await rows_in_order(conn, table, hits)
    return rows, {hit.key: hit.score for hit in hits}, total


async def reconcile_coded_rows(
    conn: AsyncConnection, table: Table, query: CodedReconcileQuery
) -> tuple[list[RowMapping], Scores, int]:
    """Run a query for a reference resource and load the rows it ranks."""
    if query.like is not None and await coded_row(conn, table, query.like) is None:
        msg = f"No {noun(table)} with code {query.like!r}"
        raise NotFound(msg, loc=("body", "like"))
    hits, total = await reconcile(
        conn,
        table.name,
        query.names,
        match=query.match,
        like=query.like,
        limit=query.limit,
        offset=query.offset,
    )
    rows = await rows_in_order(conn, table, hits)
    return rows, {hit.key: hit.score for hit in hits}, total


async def rows_in_order(
    conn: AsyncConnection, table: Table, hits: Sequence[Hit]
) -> list[RowMapping]:
    """Load the rows the hits name, in the order of the hits."""
    [address] = table.primary_key.columns
    stmt = select(table).where(address.in_([hit.key for hit in hits]))
    rows = {row._mapping[address]: row._mapping for row in await conn.execute(stmt)}
    return [rows[hit.key] for hit in hits if hit.key in rows]


def index_join(table: Table) -> Any:
    """Join a resource table to its index rows, which may be missing."""
    index = INDEXES[table.name]
    [address] = table.primary_key.columns
    return table.outerjoin(index, index.c.key == address)


def stale(table: Table, *neighbours: ColumnElement[bool]) -> ColumnElement[bool]:
    """Tell whether a row is missing, or older than its resource or a neighbour."""
    index = INDEXES[table.name]
    conditions = [
        index.c.key.is_(None),
        table.c.changed_at > index.c.indexed_at,
        *neighbours,
    ]
    return or_(*conditions)


def stale_persons() -> Select[int]:
    person, tenure, position = person_table, tenure_table, position_table
    index = INDEXES[person.name]
    persons = record_table.alias("persons")
    positions = record_table.alias("positions")
    named = tenure.join(persons, person_record_join(persons))
    tenure_changed = (
        select(tenure.c.id)
        .select_from(named)
        .where(
            persons.c.resource_id == person.c.id,
            tenure.c.merged_into_id.is_(None),
            tenure.c.changed_at > index.c.indexed_at,
        )
        .exists()
    )
    position_changed = (
        select(tenure.c.id)
        .select_from(
            named.join(positions, position_record_join(positions)).join(
                position, position.c.id == positions.c.resource_id
            )
        )
        .where(
            persons.c.resource_id == person.c.id,
            tenure.c.merged_into_id.is_(None),
            position.c.changed_at > index.c.indexed_at,
        )
        .exists()
    )
    return (
        select(person.c.id)
        .select_from(index_join(person))
        .where(
            person.c.merged_into_id.is_(None),
            person.c.label.is_not(None),
            person.c.status.in_(INDEXABLE_PERSON_STATUSES),
            stale(person, tenure_changed, position_changed),
        )
    )


def stale_positions() -> Select[int]:
    position, index = position_table, INDEXES[position_table.name]
    body = body_table.alias("body")
    position_type = position_type_table.alias("position_type")
    receiving = territory_table.alias("receiving")
    joined = (
        index_join(position)
        .outerjoin(body, body.c.id == position.c.body_id)
        .outerjoin(receiving, receiving.c.id == position.c.receiving_territory_id)
        .outerjoin(position_type, position_type.c.code == position.c.position_type_code)
    )
    return (
        select(position.c.id)
        .select_from(joined)
        .where(
            position.c.merged_into_id.is_(None),
            stale(
                position,
                body.c.changed_at > index.c.indexed_at,
                position_type.c.changed_at > index.c.indexed_at,
                receiving.c.changed_at > index.c.indexed_at,
            ),
        )
    )


def stale_bodies() -> Select[int]:
    body, position, index = body_table, position_table, INDEXES[body_table.name]
    parent = body_table.alias("parent")
    body_type = body_type_table.alias("body_type")
    receiving = territory_table.alias("receiving")
    joined = (
        index_join(body)
        .outerjoin(parent, parent.c.id == body.c.parent_id)
        .outerjoin(receiving, receiving.c.id == body.c.receiving_territory_id)
        .outerjoin(body_type, body_type.c.code == body.c.body_type_code)
    )
    position_changed = (
        select(position.c.id)
        .where(
            position.c.body_id == body.c.id,
            position.c.merged_into_id.is_(None),
            position.c.changed_at > index.c.indexed_at,
        )
        .exists()
    )
    return (
        select(body.c.id)
        .select_from(joined)
        .where(
            body.c.merged_into_id.is_(None),
            stale(
                body,
                parent.c.changed_at > index.c.indexed_at,
                body_type.c.changed_at > index.c.indexed_at,
                receiving.c.changed_at > index.c.indexed_at,
                position_changed,
            ),
        )
    )


def stale_territories() -> Select[int]:
    territory, index = territory_table, INDEXES[territory_table.name]
    parent = territory_table.alias("parent")
    joined = index_join(territory).outerjoin(
        parent, parent.c.id == territory.c.parent_id
    )
    return (
        select(territory.c.id)
        .select_from(joined)
        .where(
            territory.c.merged_into_id.is_(None),
            stale(territory, parent.c.changed_at > index.c.indexed_at),
        )
    )


def stale_coded(table: Table, aligned: Column[str | None]) -> Select[str]:
    index = INDEXES[table.name]
    aligned_changed = (
        select(aligned)
        .where(
            aligned == table.c.code,
            aligned.table.c.merged_into_id.is_(None),
            aligned.table.c.changed_at > index.c.indexed_at,
        )
        .exists()
    )
    return (
        select(table.c.code)
        .select_from(index_join(table))
        .where(stale(table, aligned_changed))
    )


async def reindex[K: (int, str)](
    conn: AsyncConnection,
    key: Column[K],
    stale_keys: Select[K],
    index: Callable[[AsyncConnection, K], Awaitable[None]],
    after: K,
) -> int:
    """Index every key the select names, committing per batch; returns the count."""
    done = 0
    while True:
        stmt = stale_keys.where(key > after).order_by(key).limit(SWEEP_BATCH)
        keys: list[K] = [row[0] for row in await conn.execute(stmt)]
        if not keys:
            return done
        for value in keys:
            await index(conn, value)
            done += 1
        await conn.commit()
        after = keys[-1]


async def reindex_stale(conn: AsyncConnection) -> int:
    """Refresh every index row that is missing or behind its resource or neighbours.

    For `cadre reprocess`: a write refreshes only the row of the resource it writes,
    so a renamed position reaches its holders' rows, and a renamed body its
    positions', only here. Returns how many rows were refreshed.
    """
    done = 0
    done += await reindex(
        conn, territory_table.c.id, stale_territories(), index_territory, 0
    )
    done += await reindex(
        conn,
        body_type_table.c.code,
        stale_coded(body_type_table, body_table.c.body_type_code),
        index_body_type,
        "",
    )
    done += await reindex(
        conn,
        position_type_table.c.code,
        stale_coded(position_type_table, position_table.c.position_type_code),
        index_position_type,
        "",
    )
    done += await reindex(conn, body_table.c.id, stale_bodies(), index_body, 0)
    done += await reindex(
        conn, position_table.c.id, stale_positions(), index_position, 0
    )
    done += await reindex(conn, person_table.c.id, stale_persons(), index_person, 0)
    return done


async def count_words(conn: AsyncConnection) -> None:
    """Count anew how many rows each index has, and how many of them use each word.

    Reads every index, which takes seconds, so it belongs to the sweep and not to a
    write. Only the words whose count moved are written.
    """
    word = word_table
    for resource, index in INDEXES.items():
        counted = text(
            f"SELECT word, ndoc FROM ts_stat('SELECT words FROM {index.name}') "
            f"UNION ALL SELECT '', count(*) FROM {index.name}"
        )
        found = counted.columns(word=Text, ndoc=Integer).cte("found")
        rows = select(literal(resource), found.c.word, found.c.ndoc)
        stmt = insert(word).from_select(["resource", "word", "uses"], rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=[word.c.resource, word.c.word],
            set_={"uses": stmt.excluded.uses},
            where=word.c.uses != stmt.excluded.uses,
        )
        await conn.execute(stmt)
        gone = ~select(found.c.word).where(found.c.word == word.c.word).exists()
        await conn.execute(delete(word).where(word.c.resource == resource, gone))
        await conn.commit()
