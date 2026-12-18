'use client';

import { searchBodiesAction } from '@/app/(admin)/admin/bodies/actions';
import type { Action } from '@/components/admin/ActionForm';
import PickDialog from '@/components/admin/PickDialog';
import { searchEmpty, useSearch } from '@/components/admin/useSearch';

/**
 * Pick a body for a field, searching cadre's index as the user types.
 *
 * Many bodies share a name across territories, so each option names its
 * territory. The pick goes to `action` as the body's id.
 */
export default function BodyPickDialog({
  title,
  current,
  submit,
  clear,
  notePlaceholder,
  hidden,
  action,
  onClose,
}: {
  title: string;
  current: number | null;
  submit: string;
  clear?: string;
  notePlaceholder: string;
  hidden: Record<string, string>;
  action: Action;
  onClose: () => void;
}) {
  const search = useSearch(searchBodiesAction);
  return (
    <PickDialog
      title={title}
      searchLabel="Search bodies"
      query={search.query}
      onQuery={search.setQuery}
      options={search.hits.map((b) => ({
        key: String(b.id),
        code: b.body_type_code,
        label: b.label,
        detail:
          b.status === 'active'
            ? b.territory
            : [b.territory, b.status].filter(Boolean).join(', '),
        muted: b.status !== 'active',
      }))}
      current={current === null ? null : String(current)}
      empty={searchEmpty(search, 'a name or record key', 'body')}
      clear={clear}
      submit={submit}
      notePlaceholder={notePlaceholder}
      hidden={hidden}
      action={action}
      onClose={onClose}
    />
  );
}
