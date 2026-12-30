'use client';

import { useState } from 'react';

import { setTerritoryParentAction } from '@/app/(admin)/admin/territories/[id]/actions';
import EditButton from '@/components/admin/EditButton';
import TerritoryPickDialog from '@/components/admin/TerritoryPickDialog';

/**
 * Move a territory below another one from its header, or make it a root.
 *
 * cadre keeps the hierarchy whole: a parent below the territory's level or inside
 * its own subtree is refused, and only one of rigour's territories may be a root.
 */
export default function TerritoryParentEdit({
  territoryId,
  current,
}: {
  territoryId: number;
  current: number | null;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <EditButton label="Change parent" onClick={() => setOpen(true)} />
      {open && (
        <TerritoryPickDialog
          title="Parent territory"
          current={current}
          submit="Set parent"
          clear="Make top level"
          notePlaceholder="Why the territory moves; saved in its history"
          hidden={{ id: String(territoryId) }}
          action={setTerritoryParentAction}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}
