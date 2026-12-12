import 'server-only';

import { cache } from 'react';

import {
  among,
  ints,
  offset,
  text,
  texts,
  viewHref,
  type SearchValue,
} from '@/lib/admin/view';
import { cadreFetch } from '@/lib/cadre/client';
import { CadreError } from '@/lib/cadre/errors';
import type {
  PositionDetail,
  PositionRead,
  PositionWrite,
  Status,
} from '@/lib/cadre/types';

export const POSITIONS_PATH = '/admin/positions/';
export const PAGE_SIZE = 50;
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
export function positionsHref(view: PositionsView): string {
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
  view: PositionsView,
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

const REFUSALS: Record<number, (id: string) => string> = {
  403: () => 'Reading positions needs data-viewer.',
  404: (id) => `No position ${id}.`,
};

/**
 * Load one position for its detail view, or say why it cannot be shown.
 *
 * The view's layout and its tab share one call per request. A refusal is a sentence
 * for the page, never a thrown error, so no tab renders half a position.
 */
export const loadPosition = cache(
  async (
    id: string,
  ): Promise<{ position: PositionDetail } | { refused: string }> => {
    if (!/^\d+$/.test(id)) return { refused: REFUSALS[404](id) };
    try {
      return {
        position: await cadreFetch<PositionDetail>(`/positions/${id}`),
      };
    } catch (error) {
      const refusal = error instanceof CadreError && REFUSALS[error.status];
      if (!refusal) throw error;
      return { refused: refusal(id) };
    }
  },
);

/**
 * Change a position's type or territory, as the detail view's dialogs do.
 *
 * The write addresses the position by its `ep` record and changes only the fields
 * given: a null type takes the position back to the alignment queue.
 */
export function writePosition(
  id: number,
  change: Pick<PositionWrite, 'position_type_code' | 'territory'>,
): Promise<PositionDetail> {
  return cadreFetch<PositionDetail>(`/positions/r/ep/${id}`, {
    method: 'PATCH',
    body: change,
  });
}
