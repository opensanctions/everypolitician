import Link from 'next/link';
import { ButtonGroup } from 'react-bootstrap';

import { DEFAULT_SORT, LIST_SORTS } from '@/lib/admin/view';
import type { ListSort } from '@/lib/cadre/types';

/**
 * Switch an index list between its orders from a row of buttons.
 *
 * Each button links to the list in that order, so the choice lands in the URL like a
 * filter; the default order is the bare URL.
 */
export default function SortButtons({
  sort = DEFAULT_SORT,
  hrefFor,
}: {
  sort?: ListSort;
  hrefFor: (sort: ListSort | undefined) => string;
}) {
  return (
    <ButtonGroup size="sm" aria-label="Sort" className="ms-auto">
      {LIST_SORTS.map(([option, label]) => (
        <Link
          key={option}
          href={hrefFor(option === DEFAULT_SORT ? undefined : option)}
          className={`btn btn-outline-secondary${sort === option ? ' active' : ''}`}
          aria-current={sort === option ? 'page' : undefined}
        >
          {label}
        </Link>
      ))}
    </ButtonGroup>
  );
}
