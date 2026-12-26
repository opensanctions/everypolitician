import Link from 'next/link';
import { ChevronDown, ChevronExpand, ChevronUp } from 'react-bootstrap-icons';

import {
  NATURAL_ORDER,
  nextSorting,
  type SortKey,
  type Sorting,
} from '@/lib/admin/view';

/** How a table's headers sort it: the current order, the default, and their links. */
export type TableSorting<T extends SortKey> = {
  current: Sorting<T>;
  fallback: T;
  hrefFor: (next: Sorting<T>) => string;
};

/**
 * Head a table column that the list can be sorted by.
 *
 * The header links to the next of its three states, natural, reversed and off, and
 * its chevron shows the direction it is in. Without `sorting`, as on a tab that
 * reuses the table, it is a plain header.
 */
export default function SortHeader<T extends SortKey>({
  column,
  sorting,
  children,
}: React.PropsWithChildren<{ column: T; sorting?: TableSorting<T> }>) {
  if (!sorting) return <th>{children}</th>;
  const { current, fallback, hrefFor } = sorting;
  const active = (current.sort ?? fallback) === column;
  const order = current.order ?? NATURAL_ORDER[column];
  const Icon = !active
    ? ChevronExpand
    : order === 'asc'
      ? ChevronUp
      : ChevronDown;
  return (
    <th
      aria-sort={
        active ? (order === 'asc' ? 'ascending' : 'descending') : undefined
      }
    >
      <Link
        href={hrefFor(nextSorting(column, current, fallback))}
        className="link-body-emphasis text-decoration-none d-inline-flex align-items-center gap-1"
      >
        {children}
        <Icon aria-hidden className={active ? undefined : 'opacity-50'} />
      </Link>
    </th>
  );
}
