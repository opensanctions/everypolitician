'use client';

import { useCallback, useState } from 'react';
import { Button, FormControl, FormLabel, FormText } from 'react-bootstrap';

import { createJobAction } from '@/app/(admin)/admin/accounts/actions';
import ActionDialog from '@/components/admin/ActionDialog';
import RoleFields from '@/components/admin/RoleFields';
import SecretDialog from '@/components/admin/SecretDialog';

/** Create a job account and show its secret once. */
export default function NewJobButton() {
  const [step, setStep] = useState<'closed' | 'form' | 'secret'>('closed');
  const [name, setName] = useState('');
  const [secret, setSecret] = useState('');
  const close = useCallback(() => {
    setStep('closed');
    setSecret('');
  }, []);
  const created = useCallback((result: { secret?: string }) => {
    setSecret(result.secret ?? '');
    setStep('secret');
  }, []);

  return (
    <>
      <Button size="sm" variant="primary" onClick={() => setStep('form')}>
        New job account
      </Button>
      {step === 'form' && (
        <ActionDialog
          title="New job account"
          submit="Create account"
          notePlaceholder="Why the account is created; saved on its creation event"
          action={createJobAction}
          onDone={created}
          onCancel={close}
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
        </ActionDialog>
      )}
      {step === 'secret' && (
        <SecretDialog
          title="Account created"
          subject={name}
          secret={secret}
          onClose={close}
        />
      )}
    </>
  );
}
