'use client';

import { useState } from 'react';

import { setPositionTerritoryAction } from '@/app/(admin)/admin/positions/[id]/actions';
import EditButton from '@/components/admin/EditButton';
import TerritoryPickDialog from '@/components/admin/TerritoryPickDialog';

/**
 * Link a position to another territory from its header.
 *
 * There is no clearing: every position has a territory.
 */
export default function PositionTerritoryEdit({
  positionId,
  current,
}: {
  positionId: number;
  current: number;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <EditButton label="Change territory" onClick={() => setOpen(true)} />
      {open && (
        <TerritoryPickDialog
          title="Territory"
          current={current}
          submit="Set territory"
          notePlaceholder="Why the position belongs there"
          hidden={{ id: String(positionId) }}
          action={setPositionTerritoryAction}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}
