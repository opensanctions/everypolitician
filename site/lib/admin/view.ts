// An admin list keeps its search, filters and page in the URL, so a view can be
// linked, reloaded and stepped through with the back button. These build those URLs
// and read them back from Next's `searchParams`.

import type { ListSort } from '@/lib/cadre/types';

/** How many rows every admin list, tab and history shows per page. */
export const PAGE_SIZE = 20;

/** The orders an index list offers, each with the label its sort buttons show. */
export const LIST_SORTS: readonly [ListSort, string][] = [
  ['changed', 'Modified'],
  ['created', 'Created'],
  ['label', 'Name'],
];

/** The order an index list reads in when its URL names none. */
export const DEFAULT_SORT: ListSort = 'changed';

/** Read a list's sort; an absent or unknown one is the default, left out of the URL. */
export function sort(value: SearchValue): ListSort | undefined {
  const allowed = LIST_SORTS.map(([s]) => s);
  return among(value, allowed).find((s) => s !== DEFAULT_SORT);
}

/** A value of Next's `searchParams`: absent, once, or repeated. */
export type SearchValue = string | string[] | undefined;

/** The query of a view's URL; an absent or empty value is left out. */
export type ViewParams = Record<
  string,
  string | number | readonly (string | number)[] | undefined
>;

/**
 * Build the URL of a list view, every filter a query parameter.
 *
 * Several values of one filter repeat its key, as cadre's lists take them. Callers
 * pass `undefined` for a default, so the bare path is the unfiltered view.
 */
export function viewHref(path: string, params: ViewParams): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    for (const item of [value].flat()) {
      if (item !== undefined && item !== '') query.append(key, String(item));
    }
  }
  const qs = query.toString();
  return qs ? `${path}?${qs}` : path;
}

/** Read every non-empty value of a parameter, trimmed. */
export function texts(value: SearchValue): string[] {
  return [value]
    .flat()
    .map((v) => v?.trim())
    .filter((v): v is string => !!v);
}

/** Read a parameter's first non-empty value, trimmed. */
export function text(value: SearchValue): string | undefined {
  return texts(value)[0];
}

/** Read the values of a parameter that are ids, dropping any that are not. */
export function ints(value: SearchValue): number[] {
  return texts(value)
    .filter((v) => /^\d+$/.test(v))
    .map(Number);
}

/** Read a list's offset; anything but a whole number is the first page. */
export function offset(value: SearchValue): number {
  const v = text(value);
  return v && /^\d+$/.test(v) ? Number(v) : 0;
}

/** Read the values of a parameter that are among the allowed ones. */
export function among<T extends string>(
  value: SearchValue,
  allowed: readonly T[],
): T[] {
  return texts(value).filter((v): v is T => allowed.includes(v as T));
}

/** Return the pager's links for a view whose only state is its offset, such as a tab. */
export function offsetHref(path: string): (offset: number) => string {
  return (offset) => viewHref(path, { offset: offset || undefined });
}
