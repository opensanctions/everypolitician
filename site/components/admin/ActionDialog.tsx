'use client';

import { useId } from 'react';
import { Modal, ModalHeader, ModalTitle } from 'react-bootstrap';

import ActionForm from '@/components/admin/ActionForm';
import styles from '@/styles/admin/ActionDialog.module.scss';

/**
 * Focus a dialog as it opens, unless one of its fields took focus first.
 *
 * For a dialog's `onEntered`, with the dialog's own `autoFocus` off: on, the
 * dialog takes focus from the field an `autoFocus` prop gave it.
 */
export function focusDialog(dialog: HTMLElement): void {
  if (!dialog.contains(document.activeElement)) dialog.focus();
}

/**
 * Ask for one write to cadre in a dialog, with a note for the audit log.
 *
 * Every form dialog is one of these: its fields, its button, and the action that
 * makes the write. cadre's refusal (a 409, a 400) shows in the dialog as cadre's
 * sentence; on success `onDone` gets the result, with any secret to show once.
 */
export default function ActionDialog({
  title,
  subject,
  size,
  onCancel,
  ...form
}: React.ComponentProps<typeof ActionForm> & {
  title: string;
  subject?: string;
  size?: 'lg' | 'xl';
  onCancel: () => void;
}) {
  const titleId = useId();
  return (
    <Modal
      show
      size={size}
      onHide={onCancel}
      aria-labelledby={titleId}
      autoFocus={false}
      onEntered={focusDialog}
      className={styles.stacked}
      backdropClassName={styles.stackedBackdrop}
    >
      <ModalHeader closeButton>
        <ModalTitle id={titleId} className={styles.title}>
          {title}
        </ModalTitle>
        {subject && <span className={styles.subject}>{subject}</span>}
      </ModalHeader>
      <ActionForm
        {...form}
        onCancel={onCancel}
        bodyClassName={`modal-body ${styles.body}`}
        footerClassName="modal-footer"
      />
    </Modal>
  );
}
