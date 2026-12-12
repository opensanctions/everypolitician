'use client';

import { useCallback, useState } from 'react';
import { Button } from 'react-bootstrap';

import { rotateMySecretAction } from '@/app/(admin)/admin/accounts/actions';
import ActionDialog from '@/components/admin/ActionDialog';
import SecretDialog from '@/components/admin/SecretDialog';

/** Make the signed-in user a personal secret, replacing any earlier one. */
export default function MySecretButton({ name }: { name: string }) {
  const [step, setStep] = useState<'closed' | 'confirm' | 'secret'>('closed');
  const [secret, setSecret] = useState('');
  const close = useCallback(() => {
    setStep('closed');
    setSecret('');
  }, []);
  const made = useCallback((result: { secret?: string }) => {
    setSecret(result.secret ?? '');
    setStep('secret');
  }, []);

  return (
    <>
      <Button
        size="sm"
        variant="outline-secondary"
        onClick={() => setStep('confirm')}
      >
        Create secret…
      </Button>
      {step === 'confirm' && (
        <ActionDialog
          title="Create your personal secret"
          submit="Create secret"
          notePlaceholder="What the secret is for"
          action={rotateMySecretAction}
          onDone={made}
          onCancel={close}
        >
          <p className="mb-0">
            The secret acts as you, with your roles. Any secret you made before
            stops working.
          </p>
        </ActionDialog>
      )}
      {step === 'secret' && (
        <SecretDialog
          title="Your personal secret"
          subject={name}
          secret={secret}
          own
          onClose={close}
        />
      )}
    </>
  );
}
