'use client';

import { useState } from 'react';

import ActionDialog from '@/components/admin/ActionDialog';
import SecretDialog from '@/components/admin/SecretDialog';

/**
 * Ask for a write that makes a secret, then show that secret once.
 *
 * Creating a job account and rotating any secret go through this: the action
 * dialog until cadre answers, then the secret dialog in its place.
 */
export default function SecretActionDialog({
  secretTitle,
  secretSubject,
  own,
  onClose,
  ...dialog
}: Omit<React.ComponentProps<typeof ActionDialog>, 'onDone' | 'onCancel'> & {
  secretTitle: string;
  secretSubject: string;
  own?: boolean;
  onClose: () => void;
}) {
  const [secret, setSecret] = useState<string>();
  if (secret !== undefined) {
    return (
      <SecretDialog
        title={secretTitle}
        subject={secretSubject}
        secret={secret}
        own={own}
        onClose={onClose}
      />
    );
  }
  return (
    <ActionDialog
      {...dialog}
      onDone={(result) => setSecret(result.secret ?? '')}
      onCancel={onClose}
    />
  );
}
