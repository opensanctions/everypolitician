'use client';

import { useState } from 'react';

import { setPositionTypeAction } from '@/app/(admin)/admin/positions/[id]/actions';
import EditButton from '@/components/admin/EditButton';
import PickDialog from '@/components/admin/PickDialog';

type TypeOption = { code: string; label: string };

/** Keep the types whose code and label hold every word of the query. */
export function matchTypes(types: TypeOption[], query: string): TypeOption[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  return types.filter((t) => {
    const text = `${t.code} ${t.label}`.toLowerCase();
    return words.every((word) => text.includes(word));
  });
}

function TypeDialog({
  positionId,
  current,
  types,
  onClose,
}: {
  positionId: number;
  current: string | null;
  types: TypeOption[];
  onClose: () => void;
}) {
  const [query, setQuery] = useState('');
  const matching = matchTypes(types, query);
  const ordered = query
    ? matching
    : [
        ...matching.filter((t) => t.code === current),
        ...matching.filter((t) => t.code !== current),
      ];
  return (
    <PickDialog
      title="Position type"
      searchLabel="Search position types"
      query={query}
      onQuery={setQuery}
      options={ordered.map((t) => ({
        key: t.code,
        code: t.code,
        label: t.label,
      }))}
      current={current}
      empty="No position type matches."
      clear="Clear type"
      submit="Set type"
      notePlaceholder="Why this type fits"
      hidden={{ id: String(positionId) }}
      action={setPositionTypeAction}
      onClose={onClose}
    />
  );
}

/**
 * Align a position to a type, or send it back to the queue, from its header.
 *
 * Every type comes along as props, a short list searched in the browser.
 */
export default function PositionTypeEdit(props: {
  positionId: number;
  current: string | null;
  types: TypeOption[];
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <EditButton label="Change type" onClick={() => setOpen(true)} />
      {open && <TypeDialog {...props} onClose={() => setOpen(false)} />}
    </>
  );
}
