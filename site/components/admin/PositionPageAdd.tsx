'use client';

import { useState } from 'react';
import { Button, FormControl, FormGroup, FormLabel } from 'react-bootstrap';
import { Plus } from 'react-bootstrap-icons';

import { createPositionPageAction } from '@/app/(admin)/admin/positions/[id]/actions';
import ActionDialog from '@/components/admin/ActionDialog';

/** Queue a URL for the holder workflow to read, with how it was found. */
export default function PositionPageAdd({
  positionId,
}: {
  positionId: number;
}) {
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);
  return (
    <>
      <Button size="sm" variant="primary" onClick={() => setOpen(true)}>
        <Plus aria-hidden="true" />
        Add URL
      </Button>
      {open && (
        <ActionDialog
          title="Add URL"
          submit="Add URL"
          notePlaceholder="Why the page describes this position"
          hidden={{ id: String(positionId) }}
          action={createPositionPageAction}
          onDone={close}
          onCancel={close}
        >
          <FormGroup controlId="page-url">
            <FormLabel>URL</FormLabel>
            <FormControl name="url" type="url" data-autofocus required />
          </FormGroup>
          <FormGroup controlId="page-method">
            <FormLabel>
              Method <span className="small text-body-secondary">optional</span>
            </FormLabel>
            <FormControl
              name="method"
              placeholder="e.g. manual browse, search outcome"
            />
          </FormGroup>
        </ActionDialog>
      )}
    </>
  );
}
