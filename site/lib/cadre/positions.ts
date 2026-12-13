import 'server-only';

import { POSITIONS_PATH } from '@/lib/admin/paths';
import {
  PAGE_SIZE,
  among,
  ints,
  offset,
  text,
  texts,
  viewHref,
  type SearchValue,
} from '@/lib/admin/view';
import { cadreFetch } from '@/lib/cadre/client';
import { resourceLoader } from '@/lib/cadre/load';
import type {
  PositionDetail,
  PositionRead,
  PositionWrite,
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
 * Change a position's type, territory or body, as the detail view's dialogs do.
 *
 * The write addresses the position by its `ep` record and changes only the fields
 * given, with a note for its history: a null type takes the position back to the
 * alignment queue.
 */
export function writePosition(
  id: number,
  change: Pick<PositionWrite, 'position_type_code' | 'territory' | 'body'>,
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
