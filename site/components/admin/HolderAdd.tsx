'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { Button } from 'react-bootstrap';
import { Plus } from 'react-bootstrap-icons';

import { createTenureAction } from '@/app/(admin)/admin/tenures/actions';
import PersonPickDialog from '@/components/admin/PersonPickDialog';

/**
 * Add a holder to a position: pick the person, and a tenure is made for them.
 *
 * The new tenure opens straight away, since its dates are facts added there.
 */
export default function HolderAdd({ positionId }: { positionId: number }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button
        size="sm"
        variant="outline-secondary"
        onClick={() => setOpen(true)}
      >
        <Plus aria-hidden="true" />
        Add holder…
      </Button>
      {open && (
        <PersonPickDialog
          title="Add holder"
          submit="Add holder"
          notePlaceholder="Where the holder was found"
          hidden={{ id: String(positionId) }}
          action={createTenureAction}
          onDone={({ href }) => {
            setOpen(false);
            if (href) router.push(href);
          }}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}
