'use client';

import { useEffect, useState } from 'react';

import {
  searchTerritoriesAction,
  setPositionTerritoryAction,
  type TerritoryOption,
} from '@/app/(admin)/admin/positions/[id]/actions';
import EditButton from '@/components/admin/EditButton';
import PickDialog from '@/components/admin/PickDialog';

const DEBOUNCE_MS = 200;

function TerritoryDialog({
  positionId,
  current,
  onClose,
}: {
  positionId: number;
  current: TerritoryOption;
  onClose: () => void;
}) {
  const [query, setQuery] = useState('');
  const [found, setFound] = useState<{ q: string; hits: TerritoryOption[] }>();

  useEffect(() => {
    const q = query.trim();
    if (!q) return;
    // An answer to an older query, arriving late, must not replace a newer one.
    let stale = false;
    const timer = setTimeout(async () => {
      const hits = await searchTerritoriesAction(q);
      if (!stale) setFound({ q, hits });
    }, DEBOUNCE_MS);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [query]);

  const q = query.trim();
  // While a search runs, the previous answer stays on screen.
  const shown = q ? (found?.hits ?? []) : [];
  const searching = q !== '' && found?.q !== q;
  const empty = !q
    ? 'Start typing a name, code or record key.'
    : searching
      ? 'Searching…'
      : 'No territory matches.';
  return (
    <PickDialog
      title="Territory"
      searchLabel="Search territories"
      query={query}
      onQuery={setQuery}
      options={shown.map((t) => ({
        key: String(t.id),
        code: t.code,
        label: t.label,
        detail: t.status === 'active' ? t.level : `${t.level}, ${t.status}`,
        muted: t.status !== 'active',
      }))}
      current={String(current.id)}
      empty={empty}
      submit="Set territory"
      onPick={(key) => setPositionTerritoryAction(positionId, Number(key))}
      onClose={onClose}
    />
  );
}

/**
 * Link a position to another territory from its header.
 *
 * Territories are too many to send along, so the dialog searches cadre's index as
 * the user types. There is no clearing: every position has a territory.
 */
export default function PositionTerritoryEdit(props: {
  positionId: number;
  current: TerritoryOption;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <EditButton label="Change territory" onClick={() => setOpen(true)} />
      {open && <TerritoryDialog {...props} onClose={() => setOpen(false)} />}
    </>
  );
}
