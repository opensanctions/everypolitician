import 'server-only';

import { POSITIONS_PATH } from '@/lib/admin/paths';
import {
  DEFAULT_SORT,
  LIST_SORTS,
  PAGE_SIZE,
  among,
  ints,
  offset,
  sorting,
  text,
  texts,
  viewHref,
  type SearchValue,
} from '@/lib/admin/view';
import { cadreFetch } from '@/lib/cadre/client';
import { CadreError } from '@/lib/cadre/errors';
import { resourceLoader } from '@/lib/cadre/load';
import type {
  ListSort,
  PositionDetail,
  PositionHit,
  PositionRead,
  PositionWrite,
  SortOrder,
  Status,
} from '@/lib/cadre/types';

export const STATUSES: readonly Status[] = [
  'active',
  'dissolved',
  'historical',
];

/** The search, filters and page of the positions list, as its URL carries them. */
export type PositionsView = {
  q?: string;
  type: string[];
  aligned?: 'true' | 'false';
  status: Status[];
  territory: number[];
  body: number[];
  sort?: ListSort;
  order?: SortOrder;
  offset: number;
};

/** Read the positions list's view from its URL, dropping values it cannot use. */
export function parsePositionsView(
  params: Record<string, SearchValue>,
): PositionsView {
  return {
    q: text(params.q),
    type: texts(params.type),
    aligned: among(params.aligned, ['true', 'false'] as const)[0],
    status: among(params.status, STATUSES),
    territory: ints(params.territory),
    body: ints(params.body),
    ...sorting(params, LIST_SORTS, DEFAULT_SORT),
    offset: offset(params.offset),
  };
}

/** Build the URL of a positions list view; the first page leaves out its offset. */
export function positionsHref(view: Partial<PositionsView>): string {
  return viewHref(POSITIONS_PATH, {
    q: view.q,
    type: view.type,
    aligned: view.aligned,
    status: view.status,
    territory: view.territory,
    body: view.body,
    sort: view.sort,
    order: view.order,
    offset: view.offset || undefined,
  });
}

/** Return the page of positions a list view shows, and how many match in all. */
export function listPositions(
  view: Partial<PositionsView>,
): Promise<{ results: PositionRead[]; total: number }> {
  return cadreFetch('/positions', {
    query: {
      limit: PAGE_SIZE,
      offset: view.offset,
      sort: view.sort,
      order: view.order,
      q: view.q,
      position_type: view.type,
      aligned: view.aligned,
      status: view.status,
      territory: view.territory,
      body: view.body,
    },
  });
}

/** Load one position for its detail view, or say why it cannot be shown. */
export const loadPosition = resourceLoader<PositionDetail>(
  '/positions',
  'position',
);

/**
 * Find positions by name or record key, best match first, for a picker.
 *
 * Every word must match a prefix in the position's index row. Text with nothing
 * to search for, which cadre refuses, finds nothing.
 */
export async function searchPositions(
  q: string,
  limit = 20,
): Promise<PositionHit[]> {
  if (!q.trim()) return [];
  try {
    const page = await cadreFetch<{ results: PositionHit[] }>(
      '/positions/_reconcile',
      { method: 'POST', body: { names: [q], match: 'all', limit } },
    );
    return page.results;
  } catch (error) {
    if (error instanceof CadreError && error.status === 400) return [];
    throw error;
  }
}

/**
 * Create a position with a name and a territory, known by its `ep` record alone.
 *
 * It starts in the alignment queue; its type and body are set on its page.
 */
export function createPosition(
  name: string,
  territory: number,
  note?: string,
): Promise<PositionDetail> {
  return cadreFetch<PositionDetail>('/positions', {
    method: 'POST',
    body: {
      facts: { name: [{ value: name }] },
      territory: { namespace: 'ep', key: String(territory) },
      audit: note ? { note } : undefined,
    },
  });
}

/**
 * Change a position's type, territory or body, as the detail view's dialogs do.
 *
 * The write addresses the position by its `ep` record and changes only the fields
 * given, with a note for its history: a null type takes the position back to the
 * alignment queue.
 */
export function writePosition(
  id: number,
  change: Pick<
    PositionWrite,
    'position_type_code' | 'territory' | 'receiving_territory' | 'body'
  >,
  note?: string,
): Promise<PositionDetail> {
  const body: Partial<PositionWrite> = {
    ...change,
    audit: note ? { note } : undefined,
  };
  return cadreFetch<PositionDetail>(`/positions/r/ep/${id}`, {
    method: 'PATCH',
    body,
  });
}
