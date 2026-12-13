import 'server-only';

import { BODIES_PATH } from '@/lib/admin/paths';
import {
  PAGE_SIZE,
  ints,
  offset,
  text,
  texts,
  viewHref,
  type SearchValue,
} from '@/lib/admin/view';
import { cadreFetch } from '@/lib/cadre/client';
import { resourceLoader } from '@/lib/cadre/load';
import type { BodyDetail, BodyRead, BodyWrite } from '@/lib/cadre/types';

/** The search, filters and page of the bodies list, as its URL carries them. */
export type BodiesView = {
  q?: string;
  type: string[];
  territory: number[];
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
    offset: offset(params.offset),
  };
}

/** Build the URL of a bodies list view; the first page leaves out its offset. */
export function bodiesHref(view: Partial<BodiesView>): string {
  return viewHref(BODIES_PATH, {
    q: view.q,
    type: view.type,
    territory: view.territory,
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
      q: view.q,
      body_type: view.type,
      territory: view.territory,
    },
  });
}

/** Load one body for its detail view, or say why it cannot be shown. */
export const loadBody = resourceLoader<BodyDetail>('/bodies', 'body');

/**
 * Change a body's type or territory, as the detail view's dialogs do.
 *
 * The write addresses the body by its `ep` record and changes only the fields
 * given, with a note for its history: a null type leaves the body unaligned.
 */
export function writeBody(
  id: number,
  change: Pick<BodyWrite, 'body_type_code' | 'territory'>,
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
