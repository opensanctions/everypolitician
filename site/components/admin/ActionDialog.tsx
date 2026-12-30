'use client';

import ActionForm from '@/components/admin/ActionForm';
import Dialog from '@/components/admin/Dialog';

/**
 * Ask for one write to cadre in a dialog: its fields, a note, and its button.
 *
 * cadre's refusal (a 409, a 400) shows in the dialog as cadre's sentence; on
 * success `onDone` gets what the write handed back, such as a secret to show once.
 */
export default function ActionDialog({
  title,
  subject,
  size,
  onCancel,
  ...form
}: Omit<React.ComponentProps<typeof ActionForm>, 'layout'> & {
  title: string;
  subject?: string;
  size?: 'lg' | 'xl';
  onCancel: () => void;
}) {
  return (
    <Dialog title={title} subject={subject} size={size} onHide={onCancel}>
      <ActionForm {...form} layout="dialog" onCancel={onCancel} />
    </Dialog>
  );
}
