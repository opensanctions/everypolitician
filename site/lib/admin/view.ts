// An admin list keeps its search, filters and page in the URL, so a view can be
// linked, reloaded and stepped through with the back button. These build those URLs
// and read them back from Next's `searchParams`.

import type { ListSort, SortOrder, TenureSort } from '@/lib/cadre/types';

/** How many rows every admin list, tab and history shows per page. */
export const PAGE_SIZE = 20;

/** The orders an index list offers, each a sortable column of its table. */
export const LIST_SORTS: readonly ListSort[] = ['changed', 'created', 'label'];

/** The order an index list reads in when its URL names none. */
export const DEFAULT_SORT: ListSort = 'changed';

/** A sortable column of an admin table, as cadre names its order. */
export type SortKey = ListSort | TenureSort;

/** The direction each column sorts in first: dates newest first, names A to Z. */
export const NATURAL_ORDER: Record<SortKey, SortOrder> = {
  changed: 'desc',
  created: 'desc',
  label: 'asc',
  start: 'desc',
  end: 'desc',
  person: 'asc',
  position: 'asc',
};

const ORDERS: readonly SortOrder[] = ['asc', 'desc'];

/**
 * A list's order as its URL carries it: no `sort` is the page's default column, no
 * `order` the column's natural direction, so a bare URL is the default view.
 */
export type Sorting<T extends SortKey> = { sort?: T; order?: SortOrder };

/** Read a list's order from its URL, leaving out what is the default anyway. */
export function sorting<T extends SortKey>(
  params: Record<string, SearchValue>,
  allowed: readonly T[],
  fallback: T,
): Sorting<T> {
  const sort = among(params.sort, allowed)[0] ?? fallback;
  const order = among(params.order, ORDERS)[0];
  return {
    sort: sort === fallback ? undefined : sort,
    order: order === NATURAL_ORDER[sort] ? undefined : order,
  };
}

/** Spell out a list's order for cadre, which has no notion of a default column. */
export function sortQuery<T extends SortKey>(
  { sort, order }: Sorting<T>,
  fallback: T,
): { sort: T; order: SortOrder } {
  const key = sort ?? fallback;
  return { sort: key, order: order ?? NATURAL_ORDER[key] };
}

/**
 * Return the order a click on a column's header leads to.
 *
 * A column goes from its natural direction to the reverse and then back to the
 * page's default, so three clicks undo a sort.
 */
export function nextSorting<T extends SortKey>(
  column: T,
  current: Sorting<T>,
  fallback: T,
): Sorting<T> {
  if ((current.sort ?? fallback) !== column) {
    return { sort: column === fallback ? undefined : column };
  }
  if (current.order === undefined) {
    const natural = NATURAL_ORDER[column];
    return { sort: current.sort, order: natural === 'asc' ? 'desc' : 'asc' };
  }
  return {};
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
