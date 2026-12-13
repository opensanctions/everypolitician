import 'server-only';

import { cache } from 'react';

import { cadreFetch, cadreShared, LIST_LIMIT, whole } from '@/lib/cadre/client';
import { CadreError } from '@/lib/cadre/errors';
import type {
  BodyDetail,
  BodyType,
  PersonDetail,
  PositionDetail,
  PositionType,
  TerritoryDetail,
} from '@/lib/cadre/types';

// cadre's reads name territories, bodies, positions and persons by id and types by
// code. These look them up for display, each at most once per request however many
// rows, headers and filter pills ask. Resources are read as the signed-in user and
// kept for the request only; the body and position types are shared lists.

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

/**
 * Look a territory up by its code, as country values name it, or say there is none.
 *
 * Codes are the keys of the `rigour` records the territory job writes. A code
 * cadre does not hold, or a territory it refuses to show, is null rather than an
 * error, so a value it cannot label still shows.
 */
export const getTerritoryByCode = cache(
  async (code: string): Promise<TerritoryDetail | null> => {
    try {
      const key = encodeURIComponent(code);
      return await cadreFetch<TerritoryDetail>(`/territories/r/rigour/${key}`);
    } catch (error) {
      if (error instanceof CadreError) return null;
      throw error;
    }
  },
);

export const listBodyTypes = cache(async () => {
  const path = '/body-types';
  const page = await cadreShared<{ results: BodyType[]; total: number }>(path, {
    query: { limit: LIST_LIMIT },
  });
  return whole(page, path);
});

/** Return each body type's label by its code, to show beside the code. */
export const bodyTypeLabels = cache(
  async (): Promise<Map<string, string>> =>
    new Map((await listBodyTypes()).map((t) => [t.code, t.label])),
);

export const listPositionTypes = cache(async () => {
  const path = '/position-types';
  const page = await cadreShared<{ results: PositionType[]; total: number }>(
    path,
    { query: { limit: LIST_LIMIT } },
  );
  return whole(page, path);
});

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
