import 'server-only';

import { PERSONS_PATH } from '@/lib/admin/paths';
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
import { resourceLoader } from '@/lib/cadre/load';
import type {
  ListSort,
  PersonDetail,
  PersonHit,
  PersonRead,
  PersonStatus,
  SortOrder,
} from '@/lib/cadre/types';

export const PERSON_STATUSES: readonly PersonStatus[] = [
  'active',
  'pending',
  'removed',
  'restricted',
  'suppressed',
];

/** The search, filters and page of the people list, as its URL carries them. */
export type PersonsView = {
  q?: string;
  status: PersonStatus[];
  territory: number[];
  sort?: ListSort;
  order?: SortOrder;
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
    ...sorting(params, LIST_SORTS, DEFAULT_SORT),
    offset: offset(params.offset),
  };
}

/** Build the URL of a people list view; the first page leaves out its offset. */
export function personsHref(view: Partial<PersonsView>): string {
  return viewHref(PERSONS_PATH, {
    q: view.q,
    status: view.status,
    territory: view.territory,
    sort: view.sort,
    order: view.order,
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
      sort: view.sort,
      order: view.order,
      q: view.q,
      status: view.status,
      territory: view.territory,
    },
  });
}

/** The removal decisions admin takes about a person, as cadre names their routes. */
export const PERSON_DECISIONS = ['restrict', 'suppress', 'release'] as const;

export type PersonDecision = (typeof PERSON_DECISIONS)[number];

/**
 * Restrict or suppress a person, or lift that decision, with a note for its event.
 *
 * cadre refuses a release of a person no one has decided about, and the caller
 * shows its sentence.
 */
export async function decidePerson(
  id: number,
  decision: PersonDecision,
  note?: string,
): Promise<void> {
  await cadreFetch(`/persons/${id}/_${decision}`, {
    method: 'POST',
    query: { note: note || undefined },
  });
}

/** Load one person for their detail view, or say why they cannot be shown. */
export const loadPerson = resourceLoader<PersonDetail>('/persons', 'person');

/**
 * Find persons by name or record key, best match first, for a picker.
 *
 * Every word must match a prefix in the person's index row. Text with nothing to
 * search for, which cadre refuses, finds nothing.
 */
export async function searchPersons(
  q: string,
  limit = 20,
): Promise<PersonHit[]> {
  if (!q.trim()) return [];
  try {
    const page = await cadreFetch<{ results: PersonHit[] }>(
      '/persons/_reconcile',
      { method: 'POST', body: { names: [q], match: 'all', limit } },
    );
    return page.results;
  } catch (error) {
    if (error instanceof CadreError && error.status === 400) return [];
    throw error;
  }
}

/**
 * Create a person with only a name, known by their `ep` record alone.
 *
 * Everything else about them is added on their page, so the name is the one fact
 * written, with the note for its history.
 */
export function createPerson(
  name: string,
  note?: string,
): Promise<PersonDetail> {
  return cadreFetch<PersonDetail>('/persons', {
    method: 'POST',
    body: {
      facts: { name: [{ value: name }] },
      audit: note ? { note } : undefined,
    },
  });
}
