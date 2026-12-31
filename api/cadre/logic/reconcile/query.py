"""Ranking the rows of the reconcile index against names and context."""

import math
from collections.abc import Collection, Sequence
from typing import NamedTuple

from sqlalchemy import (
    ColumnElement,
    Integer,
    RowMapping,
    Table,
    Text,
    any_,
    case,
    cast,
    func,
    literal_column,
    or_,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, REAL, TSQUERY
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite, NotFound
from cadre.logic.coded import noun
from cadre.logic.distinct import distinct_from
from cadre.logic.reconcile.index import coded_row
from cadre.logic.reconcile.text import fold, misspellings, tsquery
from cadre.model import INDEXES, metadata, person_table, word_table
from cadre.shapes.reconcile import CodedReconcileQuery, Match, ReconcileQuery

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
    apart: Collection[Key] = (),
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
    row's own names and neighbours to the query and leaves it out, and with it the
    resources in `apart`, known not to be its doubles. Names in a script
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
        conditions.append(index.c.key.not_in([like, *apart]))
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
    """Run a query for a record-addressed resource and load the rows it ranks.

    The doubles of a resource leave out those marked distinct from it.
    """
    apart = [] if like is None else await distinct_from(conn, table.name, like)
    hits, total = await reconcile(
        conn,
        table.name,
        query.names,
        match=query.match,
        territory_ids=territory_ids,
        adjacent=query.adjacent,
        like=like,
        apart=apart,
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
