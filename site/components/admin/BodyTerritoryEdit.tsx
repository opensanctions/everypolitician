'use client';

import { useState } from 'react';

import { setBodyTerritoryAction } from '@/app/(admin)/admin/bodies/[id]/actions';
import EditButton from '@/components/admin/EditButton';
import TerritoryPickDialog from '@/components/admin/TerritoryPickDialog';

/**
 * Move a body to another territory, its jurisdiction, from its header.
 *
 * There is no clearing: every body has a territory.
 */
export default function BodyTerritoryEdit({
  bodyId,
  current,
}: {
  bodyId: number;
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
          notePlaceholder="Why the body belongs there"
          hidden={{ id: String(bodyId) }}
          action={setBodyTerritoryAction}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}
