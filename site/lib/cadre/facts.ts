import 'server-only';

import { cadreFetch } from '@/lib/cadre/client';
import type {
  FactProperty,
  FactsWrite,
  Language,
  RecordRef,
} from '@/lib/cadre/types';

/** A resource whose facts admin edits, as cadre names it in `/facts/_properties`. */
export type FactResource = 'position' | 'person' | 'territory' | 'tenure';

const PATHS: Record<FactResource, string> = {
  position: '/positions',
  person: '/persons',
  territory: '/territories',
  tenure: '/tenures',
};

/** Return the languages a fact's lang may name, by label, for the add dialog to offer. */
export function listLanguages(): Promise<Language[]> {
  return cadreFetch<Language[]>('/facts/_languages');
}

/** Return the properties a resource's facts may use, by name, for the add dialog to offer. */
export function listProperties(
  resource: FactResource,
): Promise<FactProperty[]> {
  return cadreFetch<FactProperty[]>('/facts/_properties', {
    query: { resource },
  });
}

/**
 * Add facts to one record of a resource, as the signed-in account.
 *
 * Sending a claim the account already holds refreshes its support, which is how a
 * value is deprecated: the claim again, with rank `deprecated`.
 */
export async function writeFacts(
  resource: FactResource,
  record: RecordRef,
  facts: FactsWrite,
  note?: string,
): Promise<void> {
  const path = `/r/${encodeURIComponent(record.namespace)}/${encodeURIComponent(record.key)}`;
  await cadreFetch(`${PATHS[resource]}${path}`, {
    method: 'PATCH',
    body: { facts, audit: note ? { note } : undefined },
  });
}

/** Retire one fact by id, whoever wrote it, with a note for the audit log. */
export async function retireFact(id: number, note?: string): Promise<void> {
  await cadreFetch(`/facts/${id}`, {
    method: 'DELETE',
    query: { note: note || undefined },
  });
}
