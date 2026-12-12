'use client';

import { useRef, useState } from 'react';

import {
  searchTerritoriesAction,
  type TerritoryOption,
} from '@/app/(admin)/admin/territories/actions';
import type { ActionResult } from '@/lib/admin/actions';
import PickDialog from '@/components/admin/PickDialog';

const DEBOUNCE_MS = 200;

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
  const [query, setQuery] = useState('');
  const [found, setFound] = useState<{ q: string; hits: TerritoryOption[] }>();

  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const latest = useRef('');

  const search = (next: string) => {
    setQuery(next);
    const q = next.trim();
    latest.current = q;
    clearTimeout(timer.current);
    if (!q) return;
    timer.current = setTimeout(async () => {
      const hits = await searchTerritoriesAction(q);
      // An answer to an older query, arriving late, must not replace a newer one.
      if (latest.current === q) setFound({ q, hits });
    }, DEBOUNCE_MS);
  };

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
      title={title}
      searchLabel="Search territories"
      query={query}
      onQuery={search}
      options={shown.map((t) => ({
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
