import 'server-only';

import { TERRITORIES_PATH } from '@/lib/admin/paths';
import {
  DEFAULT_SORT,
  LIST_SORTS,
  PAGE_SIZE,
  among,
  ints,
  offset,
  sorting,
  text,
  viewHref,
  type SearchValue,
} from '@/lib/admin/view';
import { cadreFetch } from '@/lib/cadre/client';
import { CadreError } from '@/lib/cadre/errors';
import { LEVELS } from '@/lib/cadre/format';
import { resourceLoader } from '@/lib/cadre/load';
import type {
  Level,
  ListSort,
  SortOrder,
  TerritoryDetail,
  TerritoryHit,
  TerritoryRead,
  TerritoryWrite,
} from '@/lib/cadre/types';

/** The search, filters and page of the territories list, as its URL carries them. */
export type TerritoriesView = {
  q?: string;
  level: Level[];
  parent: number[];
  sort?: ListSort;
  order?: SortOrder;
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
    ...sorting(params, LIST_SORTS, DEFAULT_SORT),
    offset: offset(params.offset),
  };
}

/** Build the URL of a territories list view; the first page leaves out its offset. */
export function territoriesHref(view: Partial<TerritoriesView>): string {
  return viewHref(TERRITORIES_PATH, {
    q: view.q,
    level: view.level,
    parent: view.parent,
    sort: view.sort,
    order: view.order,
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
      sort: view.sort,
      order: view.order,
      q: view.q,
      level: view.level,
      parent: view.parent,
    },
  });
}

/** Load one territory for its detail view, or say why it cannot be shown. */
export const loadTerritory = resourceLoader<TerritoryDetail>(
  '/territories',
  'territory',
);

/** A territory as a picker lists it. */
export type TerritoryOption = Pick<
  TerritoryDetail,
  'id' | 'code' | 'label' | 'level' | 'status'
>;

/** Reduce a territory to what a picker lists of it, to hand to the browser. */
export function territoryOption({
  id,
  code,
  label,
  level,
  status,
}: TerritoryOption): TerritoryOption {
  return { id, code, label, level, status };
}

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

/** Change the given fields of a territory, with a note for its history. */
export function writeTerritory(
  id: number,
  change: Partial<Pick<TerritoryWrite, 'code' | 'level' | 'status' | 'parent'>>,
  note?: string,
): Promise<TerritoryDetail> {
  const body: Partial<TerritoryWrite> = {
    ...change,
    audit: note ? { note } : undefined,
  };
  return cadreFetch<TerritoryDetail>(`/territories/r/ep/${id}`, {
    method: 'PATCH',
    body,
  });
}
