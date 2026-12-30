'use client';

import { useState } from 'react';
import { Button, FormControl, FormGroup, FormLabel } from 'react-bootstrap';
import { Plus } from 'react-bootstrap-icons';

import { createTermAction } from '@/app/(admin)/admin/bodies/[id]/actions';
import ActionDialog from '@/components/admin/ActionDialog';

/** Add a period to the body's calendar at the precision given by the source. */
export default function TermAdd({ bodyId }: { bodyId: number }) {
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);
  return (
    <>
      <Button size="sm" variant="primary" onClick={() => setOpen(true)}>
        <Plus aria-hidden="true" />
        Add term
      </Button>
      {open && (
        <ActionDialog
          title="Add term"
          submit="Add term"
          notePlaceholder="Why the term is being added"
          hidden={{ id: String(bodyId) }}
          action={createTermAction}
          onDone={close}
          onCancel={close}
        >
          <div>
            <div className="row g-2">
              <FormGroup className="col" controlId="term-start">
                <FormLabel>Start date</FormLabel>
                <FormControl
                  name="start_date"
                  data-autofocus
                  required
                  aria-describedby="term-precision"
                />
              </FormGroup>
              <FormGroup className="col" controlId="term-end">
                <FormLabel>End date</FormLabel>
                <FormControl
                  name="end_date"
                  required
                  aria-describedby="term-precision"
                />
              </FormGroup>
            </div>
            <div id="term-precision" className="mt-1 small text-body-secondary">
              Use YYYY, YYYY-MM or YYYY-MM-DD.
            </div>
          </div>
          <FormGroup controlId="term-label">
            <FormLabel>
              Label <span className="small text-body-secondary">optional</span>
            </FormLabel>
            <FormControl name="label" />
          </FormGroup>
          <FormGroup controlId="term-source">
            <FormLabel>
              Source URL{' '}
              <span className="small text-body-secondary">optional</span>
            </FormLabel>
            <FormControl name="source_url" type="url" />
          </FormGroup>
        </ActionDialog>
      )}
    </>
  );
}
