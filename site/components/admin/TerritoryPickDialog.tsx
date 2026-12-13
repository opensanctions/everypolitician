'use client';

import { searchTerritoriesAction } from '@/app/(admin)/admin/territories/actions';
import type { ActionResult } from '@/lib/admin/actions';
import PickDialog from '@/components/admin/PickDialog';
import { useSearch } from '@/components/admin/useSearch';

/**
 * Pick a territory for a field, searching cadre's index as the user types.
 *
 * Territories are too many to send along, so the list starts empty and fills from
 * the search; `current` is marked when a search finds it.
 */
export default function TerritoryPickDialog({
  title,
  current,
  submit,
  clear,
  onPick,
  onClose,
}: {
  title: string;
  current: number | null;
  submit: string;
  clear?: string;
  onPick: (id: number | null) => Promise<ActionResult>;
  onClose: () => void;
}) {
  const { query, setQuery, hits, searching } = useSearch(
    searchTerritoriesAction,
  );
  const q = query.trim();
  const empty = !q
    ? 'Start typing a name, code or record key.'
    : searching
      ? 'Searching…'
      : 'No territory matches.';
  return (
    <PickDialog
      title={title}
      searchLabel="Search territories"
      query={query}
      onQuery={setQuery}
      options={hits.map((t) => ({
        key: String(t.id),
        code: t.code,
        label: t.label,
        detail: t.status === 'active' ? t.level : `${t.level}, ${t.status}`,
        muted: t.status !== 'active',
      }))}
      current={current === null ? null : String(current)}
      empty={empty}
      submit={submit}
      clear={clear}
      onPick={(key) => onPick(key === null ? null : Number(key))}
      onClose={onClose}
    />
  );
}
