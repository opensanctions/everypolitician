import 'server-only';

import { siteCredential, userCredential } from '@/lib/cadre/auth';
import { CadreError } from '@/lib/cadre/errors';
import type { ErrorResponse } from '@/lib/cadre/types';
import { CADRE_URL, REVALIDATE_BASE } from '@/lib/constants';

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

async function request<T>(
  path: string,
  query: Query,
  init: RequestInit,
): Promise<T> {
  const response = await fetch(cadreUrl(path, query), init);
  if (!response.ok) throw await readError(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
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
  return request<T>(path, query, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: 'no-store',
  });
}

/**
 * Read a list that is the same for every account, kept across requests under `tag`.
 *
 * For the reference lists pages label and offer values from, such as languages,
 * properties, account names and position types, whose content does not depend on
 * who reads them. cadre answers them to the site's own credential, so one copy
 * serves everyone signed in to admin, who alone reach these pages; anything whose
 * content depends on the account stays on `cadreFetch`.
 * A site write that changes the list calls `updateTag(tag)`; otherwise it expires
 * on the timer.
 */
export function cadreShared<T>(
  path: string,
  { tag, query = {} }: { tag: string; query?: Query },
): Promise<T> {
  return request<T>(path, query, {
    headers: siteCredential(),
    cache: 'force-cache',
    next: { tags: [tag], revalidate: REVALIDATE_BASE },
  });
}

// The most cadre lists in one page.
const LIST_LIMIT = 1000;

/**
 * Return every item of a cadre list in one call, failing loudly rather than truncating.
 *
 * With `tag`, the list is the same for every account and is read with `cadreShared`.
 */
export async function listAll<T>(
  path: string,
  query: Query = {},
  { tag }: { tag?: string } = {},
): Promise<T[]> {
  const paged = { ...query, limit: LIST_LIMIT };
  const page = tag
    ? await cadreShared<{ results: T[]; total: number }>(path, {
        tag,
        query: paged,
      })
    : await cadreFetch<{ results: T[]; total: number }>(path, {
        query: paged,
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
