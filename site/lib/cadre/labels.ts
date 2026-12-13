import 'server-only';

import { cache } from 'react';

import { cadreFetch, listAll } from '@/lib/cadre/client';
import type {
  BodyDetail,
  PersonDetail,
  PositionDetail,
  PositionType,
  TerritoryDetail,
} from '@/lib/cadre/types';

// cadre's reads name territories, bodies, positions and persons by id and types by
// code. These look them up for display, each at most once per request however many
// rows, headers and filter pills ask; nothing is kept across requests, since every
// call carries the signed-in user's credential.

export const getTerritory = cache((id: number): Promise<TerritoryDetail> =>
  cadreFetch<TerritoryDetail>(`/territories/${id}`),
);

export const getBody = cache((id: number): Promise<BodyDetail> =>
  cadreFetch<BodyDetail>(`/bodies/${id}`),
);

export const getPosition = cache((id: number): Promise<PositionDetail> =>
  cadreFetch<PositionDetail>(`/positions/${id}`),
);

export const getPerson = cache((id: number): Promise<PersonDetail> =>
  cadreFetch<PersonDetail>(`/persons/${id}`),
);

export const listPositionTypes = cache(() =>
  listAll<PositionType>('/position-types'),
);

/** Return each position type's label by its code, to show beside the code. */
export const positionTypeLabels = cache(
  async (): Promise<Map<string, string>> =>
    new Map((await listPositionTypes()).map((t) => [t.code, t.label])),
);

async function byId<T>(
  ids: (number | null | undefined)[],
  get: (id: number) => Promise<T>,
): Promise<Map<number, T>> {
  const distinct = [...new Set(ids.filter((id) => id != null))];
  const found = await Promise.all(distinct.map(get));
  return new Map(distinct.map((id, i) => [id, found[i]]));
}

/**
 * Fetch the territories, bodies, positions and persons a page of rows names, to
 * label them.
 *
 * A list page passes every id its rows and filter pills show; each distinct one is
 * fetched once, in parallel.
 */
export async function labelsFor({
  territories = [],
  bodies = [],
  positions = [],
  persons = [],
}: {
  territories?: (number | null | undefined)[];
  bodies?: (number | null | undefined)[];
  positions?: (number | null | undefined)[];
  persons?: (number | null | undefined)[];
}): Promise<{
  territories: Map<number, TerritoryDetail>;
  bodies: Map<number, BodyDetail>;
  positions: Map<number, PositionDetail>;
  persons: Map<number, PersonDetail>;
}> {
  const [t, b, p, h] = await Promise.all([
    byId(territories, getTerritory),
    byId(bodies, getBody),
    byId(positions, getPosition),
    byId(persons, getPerson),
  ]);
  return { territories: t, bodies: b, positions: p, persons: h };
}
