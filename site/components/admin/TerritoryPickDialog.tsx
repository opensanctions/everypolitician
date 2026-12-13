'use client';

import { searchTerritoriesAction } from '@/app/(admin)/admin/territories/actions';
import type { Action } from '@/components/admin/ActionForm';
import PickDialog from '@/components/admin/PickDialog';
import { searchEmpty, useSearch } from '@/components/admin/useSearch';

/**
 * Pick a territory for a field, searching cadre's index as the user types.
 *
 * Territories are too many to send along, so the list starts empty and fills from
 * the search; `current` is marked when a search finds it. The pick goes to
 * `action` as the territory's id.
 */
export default function TerritoryPickDialog({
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
  const search = useSearch(searchTerritoriesAction);
  return (
    <PickDialog
      title={title}
      searchLabel="Search territories"
      query={search.query}
      onQuery={search.setQuery}
      options={search.hits.map((t) => ({
        key: String(t.id),
        code: t.code,
        label: t.label,
        detail: t.status === 'active' ? t.level : `${t.level}, ${t.status}`,
        muted: t.status !== 'active',
      }))}
      current={current === null ? null : String(current)}
      empty={searchEmpty(search, 'a name, code or record key', 'territory')}
      clear={clear}
      submit={submit}
      notePlaceholder={notePlaceholder}
      hidden={hidden}
      action={action}
      onClose={onClose}
    />
  );
}
