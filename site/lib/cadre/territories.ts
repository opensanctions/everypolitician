import 'server-only';

import { cadreFetch } from '@/lib/cadre/client';
import { CadreError } from '@/lib/cadre/errors';
import type { TerritoryHit } from '@/lib/cadre/types';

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
