import 'server-only';

import { PERSONS_PATH } from '@/lib/admin/paths';
import {
  PAGE_SIZE,
  among,
  ints,
  offset,
  text,
  viewHref,
  type SearchValue,
} from '@/lib/admin/view';
import { cadreFetch } from '@/lib/cadre/client';
import { resourceLoader } from '@/lib/cadre/load';
import type { PersonDetail, PersonRead, PersonStatus } from '@/lib/cadre/types';

export const PERSON_STATUSES: readonly PersonStatus[] = [
  'active',
  'lapsed',
  'restricted',
  'suppressed',
];

/** The search, filters and page of the people list, as its URL carries them. */
export type PersonsView = {
  q?: string;
  status: PersonStatus[];
  territory: number[];
  offset: number;
};

/** Read the people list's view from its URL, dropping values it cannot use. */
export function parsePersonsView(
  params: Record<string, SearchValue>,
): PersonsView {
  return {
    q: text(params.q),
    status: among(params.status, PERSON_STATUSES),
    territory: ints(params.territory),
    offset: offset(params.offset),
  };
}

/** Build the URL of a people list view; the first page leaves out its offset. */
export function personsHref(view: Partial<PersonsView>): string {
  return viewHref(PERSONS_PATH, {
    q: view.q,
    status: view.status,
    territory: view.territory,
    offset: view.offset || undefined,
  });
}

/**
 * Return the page of persons a list view shows, and how many match in all.
 *
 * cadre lists restricted persons only to accounts that may decide about them. A
 * territory lists everyone who held a position in it or below it.
 */
export function listPersons(
  view: Partial<PersonsView>,
): Promise<{ results: PersonRead[]; total: number }> {
  return cadreFetch('/persons', {
    query: {
      limit: PAGE_SIZE,
      offset: view.offset,
      q: view.q,
      status: view.status,
      territory: view.territory,
    },
  });
}

/** Load one person for their detail view, or say why they cannot be shown. */
export const loadPerson = resourceLoader<PersonDetail>('/persons', 'person');
