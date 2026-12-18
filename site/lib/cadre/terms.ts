import 'server-only';

import { cache } from 'react';

import { cadreFetch } from '@/lib/cadre/client';
import { readOrRefuse } from '@/lib/cadre/load';
import type { Term, TermWrite } from '@/lib/cadre/types';

/** Share the full calendar, newest first, between the tab count and its page. */
export const loadTerms = cache((bodyId: number) =>
  readOrRefuse(() => listTerms(bodyId), {
    403: 'Reading terms needs data-viewer.',
    404: 'The term calendar is unavailable for this body.',
    500: 'Cadre could not load the term calendar.',
  }),
);

/** List the terms in the order supplied by cadre. */
export function listTerms(bodyId: number): Promise<Term[]> {
  return cadreFetch(`/bodies/${bodyId}/terms`);
}

/** Add an immutable term to the body's calendar. */
export function createTerm(
  bodyId: number,
  term: Omit<TermWrite, 'audit'>,
  note?: string,
): Promise<Term> {
  return cadreFetch(`/bodies/${bodyId}/terms`, {
    method: 'POST',
    body: { ...term, audit: note ? { note } : undefined },
  });
}

/** Remove one term from its body's calendar. */
export function deleteTerm(
  bodyId: number,
  termId: number,
  note?: string,
): Promise<void> {
  return cadreFetch(`/bodies/${bodyId}/terms/${termId}`, {
    method: 'DELETE',
    query: { note: note || undefined },
  });
}
