'use client';

import { useState } from 'react';

import type { Action } from '@/components/admin/ActionForm';
import EditButton from '@/components/admin/EditButton';
import TerritoryPickDialog from '@/components/admin/TerritoryPickDialog';

/**
 * Set the state or organisation a mission or diplomat is accredited to, or clear it.
 *
 * Bodies and positions share it: the field means the same on both, so only the
 * `action` that writes it differs.
 */
export default function ReceivingTerritoryEdit({
  id,
  current,
  action,
}: {
  id: number;
  current: number | null;
  action: Action;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <EditButton
        label="Change receiving territory"
        onClick={() => setOpen(true)}
      />
      {open && (
        <TerritoryPickDialog
          title="Receiving territory"
          current={current}
          submit="Set receiving territory"
          clear="Clear accreditation"
          notePlaceholder="Where the accreditation is recorded"
          hidden={{ id: String(id) }}
          action={action}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}
