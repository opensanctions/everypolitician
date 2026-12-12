import 'server-only';

import { cache } from 'react';

import { cadreFetch } from '@/lib/cadre/client';
import { CadreError } from '@/lib/cadre/errors';

/** One resource for a detail page, or the sentence that page shows instead. */
export type Loaded<T> = { item: T } | { refused: string };

/**
 * Build the loader of one kind of resource for its detail pages.
 *
 * A detail view's layout and its tab both load the resource; the loader is cached
 * per request so they share one call. A refusal (an id that is not a number, a 404,
 * a 403) comes back as a sentence for the page, never a thrown error, so no tab
 * renders half a resource. `collection` is cadre's path, such as `/positions`.
 */
export function resourceLoader<T>(collection: string, noun: string) {
  const refusals: Record<number, (id: string) => string> = {
    403: () => `Reading ${collection.slice(1)} needs data-viewer.`,
    404: (id) => `No ${noun} ${id}.`,
  };
  return cache(async (id: string): Promise<Loaded<T>> => {
    if (!/^\d+$/.test(id)) return { refused: refusals[404](id) };
    try {
      return { item: await cadreFetch<T>(`${collection}/${id}`) };
    } catch (error) {
      const refusal = error instanceof CadreError && refusals[error.status];
      if (!refusal) throw error;
      return { refused: refusal(id) };
    }
  });
}
