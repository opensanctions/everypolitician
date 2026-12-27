import 'server-only';

import { BODIES_PATH } from '@/lib/admin/paths';
import {
  DEFAULT_SORT,
  LIST_SORTS,
  PAGE_SIZE,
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
  BodyDetail,
  BodyHit,
  BodyRead,
  BodyWrite,
  ListSort,
  SortOrder,
} from '@/lib/cadre/types';

/** The search, filters and page of the bodies list, as its URL carries them. */
export type BodiesView = {
  q?: string;
  type: string[];
  territory: number[];
  sort?: ListSort;
  order?: SortOrder;
  offset: number;
};

/** Read the bodies list's view from its URL, dropping values it cannot use. */
export function parseBodiesView(
  params: Record<string, SearchValue>,
): BodiesView {
  return {
    q: text(params.q),
    type: texts(params.type),
    territory: ints(params.territory),
    ...sorting(params, LIST_SORTS, DEFAULT_SORT),
    offset: offset(params.offset),
  };
}

/** Build the URL of a bodies list view; the first page leaves out its offset. */
export function bodiesHref(view: Partial<BodiesView>): string {
  return viewHref(BODIES_PATH, {
    q: view.q,
    type: view.type,
    territory: view.territory,
    sort: view.sort,
    order: view.order,
    offset: view.offset || undefined,
  });
}

/** Return the page of bodies a list view shows, and how many match in all. */
export function listBodies(
  view: Partial<BodiesView>,
): Promise<{ results: BodyRead[]; total: number }> {
  return cadreFetch('/bodies', {
    query: {
      limit: PAGE_SIZE,
      offset: view.offset,
      sort: view.sort,
      order: view.order,
      q: view.q,
      body_type: view.type,
      territory: view.territory,
    },
  });
}

/** Load one body for its detail view, or say why it cannot be shown. */
export const loadBody = resourceLoader<BodyDetail>('/bodies', 'body');

/**
 * Find bodies by name or record key, best match first, for a picker.
 *
 * Text with nothing to search for, which cadre refuses, finds nothing.
 */
export async function searchBodies(q: string, limit = 20): Promise<BodyHit[]> {
  if (!q.trim()) return [];
  try {
    const page = await cadreFetch<{ results: BodyHit[] }>(
      '/bodies/_reconcile',
      {
        method: 'POST',
        body: { names: [q], match: 'all', limit },
      },
    );
    return page.results;
  } catch (error) {
    if (error instanceof CadreError && error.status === 400) return [];
    throw error;
  }
}

/**
 * Change a body's type, territory or parent, as the detail view's dialogs do.
 *
 * The write addresses the body by its `ep` record and changes only the fields
 * given, with a note for its history: a null type leaves the body unaligned.
 */
export function writeBody(
  id: number,
  change: Pick<
    BodyWrite,
    'body_type_code' | 'territory' | 'receiving_territory' | 'parent'
  >,
  note?: string,
): Promise<BodyDetail> {
  const body: Partial<BodyWrite> = {
    ...change,
    audit: note ? { note } : undefined,
  };
  return cadreFetch<BodyDetail>(`/bodies/r/ep/${id}`, {
    method: 'PATCH',
    body,
  });
}

/**
 * Create a body with a name and a territory, known by its `ep` record alone.
 *
 * Its type, parent and other names are set on its page.
 */
export function createBody(
  name: string,
  territory: number,
  note?: string,
): Promise<BodyDetail> {
  return cadreFetch<BodyDetail>('/bodies', {
    method: 'POST',
    body: {
      facts: { name: [{ value: name }] },
      territory: { namespace: 'ep', key: String(territory) },
      audit: note ? { note } : undefined,
    },
  });
}
