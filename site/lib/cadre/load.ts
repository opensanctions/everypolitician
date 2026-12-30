import 'server-only';

import { cache } from 'react';

import { cadreFetch } from '@/lib/cadre/client';
import { CadreError } from '@/lib/cadre/errors';

/** What a page shows: what it read, or the sentence it shows instead. */
export type Loaded<T> = { item: T } | { refused: string };

/**
 * Read a page's data, turning the refusals the page expects into its sentence.
 *
 * A page that may be refused, such as a list that needs data-viewer, says what to
 * show for each status; any other error is thrown.
 */
export async function readOrRefuse<T>(
  read: () => Promise<T>,
  refusals: Partial<Record<number, string>>,
): Promise<Loaded<T>> {
  try {
    return { item: await read() };
  } catch (error) {
    const refusal = error instanceof CadreError && refusals[error.status];
    if (!refusal) throw error;
    return { refused: refusal };
  }
}

/**
 * Build the loader of one kind of resource for its detail pages.
 *
 * A detail view's layout and its tab both load the resource; the loader is cached
 * per request so they share one call. A refusal (an id that is not a number, a 404,
 * a 403) comes back as a sentence for the page, never a thrown error, so no tab
 * renders half a resource. `collection` is cadre's path, such as `/positions`.
 */
export function resourceLoader<T>(collection: string, noun: string) {
  return cache(async (id: string): Promise<Loaded<T>> => {
    const missing = `No ${noun} ${id}.`;
    if (!/^\d+$/.test(id)) return { refused: missing };
    return readOrRefuse(() => cadreFetch<T>(`${collection}/${id}`), {
      403: `Reading ${collection.slice(1)} needs data-viewer.`,
      404: missing,
    });
  });
}
