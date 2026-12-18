'use client';

import { useState } from 'react';

import { setPositionBodyAction } from '@/app/(admin)/admin/positions/[id]/actions';
import BodyPickDialog from '@/components/admin/BodyPickDialog';
import EditButton from '@/components/admin/EditButton';

/**
 * Put a position in another body, or in none, from its header.
 *
 * The position keeps its own territory: a diplomat's post sits in a body abroad.
 */
export default function PositionBodyEdit({
  positionId,
  current,
}: {
  positionId: number;
  current: number | null;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <EditButton label="Change body" onClick={() => setOpen(true)} />
      {open && (
        <BodyPickDialog
          title="Body"
          current={current}
          submit="Set body"
          clear="No body"
          notePlaceholder="Why the position sits in this body"
          hidden={{ id: String(positionId) }}
          action={setPositionBodyAction}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}
