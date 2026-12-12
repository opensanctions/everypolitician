import 'server-only';

import { cache } from 'react';

import {
  among,
  ints,
  offset,
  text,
  viewHref,
  type SearchValue,
} from '@/lib/admin/view';
import { cadreFetch } from '@/lib/cadre/client';
import { CadreError } from '@/lib/cadre/errors';
import type {
  EventRead,
  Level,
  TerritoryDetail,
  TerritoryHit,
  TerritoryRead,
} from '@/lib/cadre/types';

export const TERRITORIES_PATH = '/admin/territories/';
export const PAGE_SIZE = 50;
export const LEVELS: readonly Level[] = [
  'international',
  'supranational',
  'national',
  'regional',
  'subregional',
  'municipal',
  'submunicipal',
];

/** The search, filters and page of the territories list, as its URL carries them. */
export type TerritoriesView = {
  q?: string;
  level: Level[];
  parent: number[];
  offset: number;
};

/** Read the territories list's view from its URL, dropping values it cannot use. */
export function parseTerritoriesView(
  params: Record<string, SearchValue>,
): TerritoriesView {
  return {
    q: text(params.q),
    level: among(params.level, LEVELS),
    parent: ints(params.parent),
    offset: offset(params.offset),
  };
}

/** Build the URL of a territories list view; the first page leaves out its offset. */
export function territoriesHref(view: Partial<TerritoriesView>): string {
  return viewHref(TERRITORIES_PATH, {
    q: view.q,
    level: view.level,
    parent: view.parent,
    offset: view.offset || undefined,
  });
}

/** Return the page of territories a list view shows, and how many match in all. */
export function listTerritories(
  view: Partial<TerritoriesView>,
): Promise<{ results: TerritoryRead[]; total: number }> {
  return cadreFetch('/territories', {
    query: {
      limit: PAGE_SIZE,
      offset: view.offset,
      q: view.q,
      level: view.level,
      parent: view.parent,
    },
  });
}

/** Return one page of a territory's history, newest first; admin only. */
export function territoryHistory(
  id: number,
  offset: number,
): Promise<{ results: EventRead[]; total: number }> {
  return cadreFetch(`/territories/${id}/history`, {
    query: { limit: PAGE_SIZE, offset },
  });
}

const REFUSALS: Record<number, (id: string) => string> = {
  403: () => 'Reading territories needs data-viewer.',
  404: (id) => `No territory ${id}.`,
};

/**
 * Load one territory for its detail view, or say why it cannot be shown.
 *
 * The view's layout and its tab share one call per request. A refusal is a sentence
 * for the page, never a thrown error, so no tab renders half a territory.
 */
export const loadTerritory = cache(
  async (
    id: string,
  ): Promise<{ territory: TerritoryDetail } | { refused: string }> => {
    if (!/^\d+$/.test(id)) return { refused: REFUSALS[404](id) };
    try {
      return {
        territory: await cadreFetch<TerritoryDetail>(`/territories/${id}`),
      };
    } catch (error) {
      const refusal = error instanceof CadreError && REFUSALS[error.status];
      if (!refusal) throw error;
      return { refused: refusal(id) };
    }
  },
);

/**
 * Find territories by name, code or record key, best match first, for a picker.
 *
 * Every word must match a prefix in the territory's index row. Text with nothing to
 * search for, which cadre refuses, finds nothing.
 */
export async function searchTerritories(
  q: string,
  limit = 20,
): Promise<TerritoryHit[]> {
  if (!q.trim()) return [];
  try {
    const page = await cadreFetch<{ results: TerritoryHit[] }>(
      '/territories/_reconcile',
      { method: 'POST', body: { names: [q], match: 'all', limit } },
    );
    return page.results;
  } catch (error) {
    if (error instanceof CadreError && error.status === 400) return [];
    throw error;
  }
}
