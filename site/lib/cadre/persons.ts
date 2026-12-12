import 'server-only';

import { PERSONS_PATH } from '@/lib/admin/paths';
import {
  PAGE_SIZE,
  offset,
  text,
  viewHref,
  type SearchValue,
} from '@/lib/admin/view';
import { cadreFetch } from '@/lib/cadre/client';
import { resourceLoader } from '@/lib/cadre/load';
import type { PersonDetail, PersonRead } from '@/lib/cadre/types';

/** The search and page of the people list, as its URL carries them. */
export type PersonsView = { q?: string; offset: number };

/** Read the people list's view from its URL, dropping values it cannot use. */
export function parsePersonsView(
  params: Record<string, SearchValue>,
): PersonsView {
  return { q: text(params.q), offset: offset(params.offset) };
}

/** Build the URL of a people list view; the first page leaves out its offset. */
export function personsHref(view: PersonsView): string {
  return viewHref(PERSONS_PATH, {
    q: view.q,
    offset: view.offset || undefined,
  });
}

/**
 * Return the page of persons a list view shows, and how many match in all.
 *
 * cadre lists restricted persons only to accounts that may decide about them.
 */
export function listPersons(
  view: PersonsView,
): Promise<{ results: PersonRead[]; total: number }> {
  return cadreFetch('/persons', {
    query: { limit: PAGE_SIZE, offset: view.offset, q: view.q },
  });
}

/** Load one person for their detail view, or say why they cannot be shown. */
export const loadPerson = resourceLoader<PersonDetail>('/persons', 'person');
