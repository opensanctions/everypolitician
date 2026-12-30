'use client';

import { useState } from 'react';
import { Button } from 'react-bootstrap';
import { Trash } from 'react-bootstrap-icons';

import { deleteTermAction } from '@/app/(admin)/admin/bodies/[id]/actions';
import ActionDialog from '@/components/admin/ActionDialog';
import Hint from '@/components/admin/Hint';
import PartialDate from '@/components/admin/PartialDate';
import type { Term } from '@/lib/cadre/types';

/** Confirm removal of one calendar entry, including terms with no label. */
export default function TermDelete({ term }: { term: Term }) {
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);
  return (
    <>
      <Hint text="Delete term">
        <Button
          variant="link"
          size="sm"
          className="p-0 text-body-secondary"
          aria-label={`Delete term starting ${term.start_date}`}
          onClick={() => setOpen(true)}
        >
          <Trash aria-hidden="true" />
        </Button>
      </Hint>
      {open && (
        <ActionDialog
          title="Delete term"
          submit="Delete term"
          danger
          notePlaceholder="Why the term is being removed"
          hidden={{ id: String(term.body_id), term_id: String(term.id) }}
          action={deleteTermAction}
          onDone={close}
          onCancel={close}
        >
          <p className="mb-0">
            Delete <strong>{term.label || 'the term'}</strong> from{' '}
            <PartialDate value={term.start_date} /> to{' '}
            <PartialDate value={term.end_date} />?
          </p>
        </ActionDialog>
      )}
    </>
  );
}
