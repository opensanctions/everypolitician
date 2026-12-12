import 'server-only';

import { userCredential } from '@/lib/cadre/auth';
import { CadreError } from '@/lib/cadre/errors';
import type { ErrorResponse } from '@/lib/cadre/types';
import { CADRE_URL } from '@/lib/constants';

export type Query = Record<
  string,
  string | number | boolean | readonly (string | number)[] | undefined
>;

function cadreUrl(path: string, query: Query): URL {
  const base = process.env.CADRE_API_URL || CADRE_URL;
  const url = new URL(`${base.replace(/\/$/, '')}/api/1${path}`);
  for (const [key, value] of Object.entries(query)) {
    // A repeated key is how cadre's list filters take several values.
    for (const item of [value].flat()) {
      if (item !== undefined) url.searchParams.append(key, String(item));
    }
  }
  return url;
}

async function readError(response: Response): Promise<CadreError> {
  try {
    const body = (await response.json()) as ErrorResponse;
    return new CadreError(response.status, body.detail, body.errors);
  } catch {
    const detail = `cadre answered ${response.status} ${response.statusText}`;
    return new CadreError(response.status, detail);
  }
}

/**
 * Call cadre as the admin user behind this request.
 *
 * Every admin page and action reaches cadre through this, so cadre authorizes and
 * audits the person. Nothing is cached: admin always shows the data as it is now.
 */
export async function cadreFetch<T>(
  path: string,
  {
    method = 'GET',
    body,
    query = {},
  }: { method?: string; body?: unknown; query?: Query } = {},
): Promise<T> {
  const headers: Record<string, string> = await userCredential();
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const response = await fetch(cadreUrl(path, query), {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: 'no-store',
  });
  if (!response.ok) throw await readError(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

// The most cadre lists in one page.
const LIST_LIMIT = 1000;

/** Return every item of a cadre list in one call, failing loudly rather than truncating. */
export async function listAll<T>(
  path: string,
  query: Query = {},
): Promise<T[]> {
  const page = await cadreFetch<{ results: T[]; total: number }>(path, {
    query: { ...query, limit: LIST_LIMIT },
  });
  if (page.total > page.results.length) {
    throw new Error(
      `cadre holds ${page.total} items at ${path}, more than one page lists`,
    );
  }
  return page.results;
}

/** Return how many items a cadre list holds for a query, as a tab's counter, without reading them. */
export async function countAll(
  path: string,
  query: Query = {},
): Promise<number> {
  const page = await cadreFetch<{ total: number }>(path, {
    query: { ...query, limit: 1 },
  });
  return page.total;
}
