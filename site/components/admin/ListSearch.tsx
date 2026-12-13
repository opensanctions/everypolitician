'use client';

import SearchInput from '@/components/admin/SearchInput';
import useUrlQuery from '@/components/admin/useUrlQuery';
import { viewHref, type ViewParams } from '@/lib/admin/view';
import styles from '@/styles/admin/ListSearch.module.scss';

/**
 * Search a paged list from its one main search box.
 *
 * The text goes into the URL as `q` beside the view's other filters, `params`, and
 * every new search starts again at the first page.
 */
export default function ListSearch({
  label,
  placeholder,
  path,
  q,
  params,
}: {
  label: string;
  placeholder: string;
  path: string;
  q?: string;
  params: ViewParams;
}) {
  const [query, search] = useUrlQuery(q, (next) =>
    viewHref(path, { q: next, ...params }),
  );
  return (
    <SearchInput
      size="lg"
      className={styles.search}
      label={label}
      placeholder={placeholder}
      value={query}
      onChange={search}
    />
  );
}
