'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { Button } from 'react-bootstrap';

import ActionDialog from '@/components/admin/ActionDialog';
import type { Action } from '@/components/admin/ActionForm';
import { formatRef } from '@/lib/cadre/format';

/**
 * Delete a resource from its page's toolbar, after a confirmation.
 *
 * cadre refuses while anything still refers to the resource, and its sentence shows
 * in the dialog; on success the action names the list to go to. `children` adds a
 * line about the resource, such as a gentler alternative.
 */
export default function DeleteButton({
  noun,
  id,
  action,
  children,
}: React.PropsWithChildren<{ noun: string; id: number; action: Action }>) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button size="sm" variant="outline-danger" onClick={() => setOpen(true)}>
        Delete
      </Button>
      {open && (
        <ActionDialog
          title={`Delete ${noun}`}
          subject={formatRef(id)}
          submit="Delete"
          danger
          notePlaceholder="Why it goes"
          hidden={{ id: String(id) }}
          action={action}
          onDone={(done) => {
            setOpen(false);
            if (done.href) router.replace(done.href);
          }}
          onCancel={() => setOpen(false)}
        >
          <p className="mb-0">
            The {noun} goes with its records and facts. A job whose source still
            has it creates it again. cadre refuses while anything still refers
            to it.
            {children && <> {children}</>}
          </p>
        </ActionDialog>
      )}
    </>
  );
}
