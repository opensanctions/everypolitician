'use client';

import { useState } from 'react';

import { setBodyTypeAction } from '@/app/(admin)/admin/bodies/[id]/actions';
import EditButton from '@/components/admin/EditButton';
import PickDialog from '@/components/admin/PickDialog';
import { matchTypes } from '@/components/admin/PositionTypeEdit';

type TypeOption = { code: string; label: string };

function TypeDialog({
  bodyId,
  current,
  types,
  onClose,
}: {
  bodyId: number;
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
      title="Body type"
      searchLabel="Search body types"
      query={query}
      onQuery={setQuery}
      options={ordered.map((t) => ({
        key: t.code,
        code: t.code,
        label: t.label,
      }))}
      current={current}
      empty="No body type matches."
      clear="Clear type"
      submit="Set type"
      notePlaceholder="Why this type fits"
      hidden={{ id: String(bodyId) }}
      action={setBodyTypeAction}
      onClose={onClose}
    />
  );
}

/**
 * Align a body to a type, or clear it, from its header.
 *
 * Every type comes along as props, a short list searched in the browser.
 */
export default function BodyTypeEdit(props: {
  bodyId: number;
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
