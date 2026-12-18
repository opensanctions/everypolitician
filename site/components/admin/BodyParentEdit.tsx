'use client';

import { useState } from 'react';

import { setBodyParentAction } from '@/app/(admin)/admin/bodies/[id]/actions';
import BodyPickDialog from '@/components/admin/BodyPickDialog';
import EditButton from '@/components/admin/EditButton';

/**
 * Make a body part of another one from its header, or make it top level.
 *
 * cadre keeps the hierarchy whole: a parent that is the body itself or inside its
 * own subtree is refused.
 */
export default function BodyParentEdit({
  bodyId,
  current,
}: {
  bodyId: number;
  current: number | null;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <EditButton label="Change parent" onClick={() => setOpen(true)} />
      {open && (
        <BodyPickDialog
          title="Parent body"
          current={current}
          submit="Set parent"
          clear="Make top level"
          notePlaceholder="Why the body is part of this one; saved in its history"
          hidden={{ id: String(bodyId) }}
          action={setBodyParentAction}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}
