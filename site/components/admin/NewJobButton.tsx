'use client';

import { useState } from 'react';
import { Button, FormControl, FormLabel, FormText } from 'react-bootstrap';

import { createJobAction } from '@/app/(admin)/admin/accounts/actions';
import RoleFields from '@/components/admin/RoleFields';
import SecretActionDialog from '@/components/admin/SecretActionDialog';

/** Create a job account and show its secret once. */
export default function NewJobButton() {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState('');
  return (
    <>
      <Button size="sm" variant="primary" onClick={() => setOpen(true)}>
        New job account
      </Button>
      {open && (
        <SecretActionDialog
          title="New job account"
          submit="Create account"
          notePlaceholder="Why the account is created; saved on its creation event"
          action={createJobAction}
          secretTitle="Account created"
          secretSubject={name}
          onClose={() => setOpen(false)}
        >
          <div>
            <FormLabel htmlFor="job-name">Name</FormLabel>
            <FormControl
              id="job-name"
              name="name"
              className="font-monospace"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <FormText>
              The job’s name as it appears in the audit log and on every fact it
              writes. The secret is shown once, on the next step.
            </FormText>
          </div>
          <RoleFields checked={['data-viewer', 'data-editor']} />
        </SecretActionDialog>
      )}
    </>
  );
}
