"""The policy side of the model, read whole and kept for a few seconds.

Position types, body types, rules, regimes and the links between them are small
tables that people edit and that every exposure question reads. One snapshot holds
what exposure needs of them, so a question about a type is a lookup and not a query.
It expires after `POLICY_TTL` seconds, in every process alike: a policy write
shows in exposure answers within that time, and nothing tells a reader sooner.
"""

from collections import defaultdict
from collections.abc import Mapping
from typing import NamedTuple

from cachetools import TTLCache
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre import settings
from cadre.model import (
    Rule,
    Territory,
    body_type_table,
    position_type_rule_table,
    position_type_table,
    regime_table,
    rule_table,
    territory_table,
)


class IssuedRule(NamedTuple):
    """A rule with the territory that issues its regime."""

    rule: Rule
    issuer: Territory


class TypePolicy(NamedTuple):
    """What exposure reads of a position type."""

    body_type_code: str | None
    topics: tuple[str, ...]
    # The rules linked to the type, in code order, wherever they apply.
    rules: tuple[IssuedRule, ...]


class Policy(NamedTuple):
    """The policy tables as exposure reads them, from one moment."""

    position_types: Mapping[str, TypePolicy]
    # The topics of each body type, by its code.
    body_topics: Mapping[str, tuple[str, ...]]

    def kind(self, position_type_code: str | None) -> TypePolicy:
        """Return what holds for a position of a type, or of none.

        A type written after the snapshot was read counts as none until the next one.
        """
        return self.position_types.get(position_type_code or "", UNTYPED)


UNTYPED = TypePolicy(None, (), ())


SNAPSHOT: TTLCache[None, Policy] = TTLCache(maxsize=1, ttl=settings.POLICY_TTL)


async def load_policy(conn: AsyncConnection) -> Policy:
    """Read the policy tables from the database."""
    issuer_ids = select(regime_table.c.issuer_id)
    stmt = select(territory_table).where(territory_table.c.id.in_(issuer_ids))
    issuers = {row.id: Territory(**row._mapping) for row in await conn.execute(stmt)}
    links = position_type_rule_table
    linked = (
        select(links.c.position_type_code, regime_table.c.issuer_id, rule_table)
        .join(rule_table, rule_table.c.code == links.c.rule_code)
        .join(regime_table, regime_table.c.code == rule_table.c.regime_code)
        .order_by(rule_table.c.code)
    )
    rules: dict[str, list[IssuedRule]] = defaultdict(list)
    for row in await conn.execute(linked):
        values = dict(row._mapping)
        type_code = values.pop("position_type_code")
        issuer = issuers[values.pop("issuer_id")]
        rules[type_code].append(IssuedRule(Rule(**values), issuer))
    types = position_type_table
    stmt = select(types.c.code, types.c.body_type_code, types.c.topics)
    position_types = {
        row.code: TypePolicy(
            row.body_type_code, tuple(row.topics), tuple(rules[row.code])
        )
        for row in await conn.execute(stmt)
    }
    stmt = select(body_type_table.c.code, body_type_table.c.topics)
    body_topics = {row.code: tuple(row.topics) for row in await conn.execute(stmt)}
    return Policy(position_types, body_topics)


async def current_policy(conn: AsyncConnection) -> Policy:
    """Return the policy snapshot, read again once it has expired.

    For exposure, which asks about the same few types for every position.
    """
    policy = SNAPSHOT.get(None)
    if policy is None:
        policy = SNAPSHOT[None] = await load_policy(conn)
    return policy
