'use client';

import { useState } from 'react';
import { FormControl, FormGroup, FormLabel, FormSelect } from 'react-bootstrap';

import { writePositionPageAction } from '@/app/(admin)/admin/positions/[id]/actions';
import ActionDialog from '@/components/admin/ActionDialog';
import EditButton from '@/components/admin/EditButton';
import { PAGE_STATUSES } from '@/lib/cadre/format';
import type { PositionPage } from '@/lib/cadre/types';

/** Correct a page's URL, how it was found, or where it stands in the queue. */
export default function PositionPageEdit({ page }: { page: PositionPage }) {
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);
  return (
    <>
      <EditButton label={`Edit ${page.url}`} onClick={() => setOpen(true)} />
      {open && (
        <ActionDialog
          title="Edit page"
          submit="Save page"
          notePlaceholder="Why the page is being changed"
          hidden={{ id: String(page.position_id), page_id: String(page.id) }}
          action={writePositionPageAction}
          onDone={close}
          onCancel={close}
        >
          <FormGroup controlId="page-url">
            <FormLabel>URL</FormLabel>
            <FormControl
              name="url"
              type="url"
              data-autofocus
              required
              defaultValue={page.url}
            />
          </FormGroup>
          <FormGroup controlId="page-method">
            <FormLabel>
              Method <span className="small text-body-secondary">optional</span>
            </FormLabel>
            <FormControl
              name="method"
              placeholder="e.g. manual browse, search outcome"
              defaultValue={page.method ?? ''}
            />
          </FormGroup>
          <FormGroup controlId="page-status">
            <FormLabel>Status</FormLabel>
            <FormSelect name="status" defaultValue={page.status}>
              {PAGE_STATUSES.map((status) => (
                <option key={status}>{status}</option>
              ))}
            </FormSelect>
          </FormGroup>
        </ActionDialog>
      )}
    </>
  );
}
