'use client';

import { useState } from 'react';
import { Button } from 'react-bootstrap';

import { rotateMySecretAction } from '@/app/(admin)/admin/accounts/actions';
import SecretActionDialog from '@/components/admin/SecretActionDialog';

/** Make the signed-in user a personal secret, replacing any earlier one. */
export default function MySecretButton({ name }: { name: string }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button
        size="sm"
        variant="outline-secondary"
        onClick={() => setOpen(true)}
      >
        Create secret…
      </Button>
      {open && (
        <SecretActionDialog
          title="Create your personal secret"
          submit="Create secret"
          notePlaceholder="What the secret is for"
          action={rotateMySecretAction}
          secretTitle="Your personal secret"
          secretSubject={name}
          own
          onClose={() => setOpen(false)}
        >
          <p className="mb-0">
            The secret acts as you, with your roles. Any secret you made before
            stops working.
          </p>
        </SecretActionDialog>
      )}
    </>
  );
}
