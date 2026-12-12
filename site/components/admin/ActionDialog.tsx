'use client';

import { startTransition, useActionState, useEffect } from 'react';
import {
  Alert,
  Button,
  FormControl,
  FormLabel,
  Modal,
  ModalBody,
  ModalFooter,
  ModalHeader,
  ModalTitle,
} from 'react-bootstrap';

import type { ActionResult } from '@/app/(admin)/admin/accounts/actions';
import styles from '@/styles/admin/ActionDialog.module.scss';

type Action = (state: ActionResult, form: FormData) => Promise<ActionResult>;

/**
 * Ask for one write to cadre in a dialog, with a note for the audit log.
 *
 * Every account dialog is one of these: its fields, its button, and the action that
 * makes the write. cadre's refusal (a 409, a 400) shows in the dialog as cadre's
 * sentence; on success `onDone` gets the result, with any secret to show once.
 */
export default function ActionDialog({
  title,
  subject,
  submit,
  danger = false,
  notePlaceholder,
  hidden = {},
  action,
  onDone,
  onCancel,
  children,
}: React.PropsWithChildren<{
  title: string;
  subject?: string;
  submit: string;
  danger?: boolean;
  notePlaceholder: string;
  hidden?: Record<string, string>;
  action: Action;
  onDone: (result: { secret?: string }) => void;
  onCancel: () => void;
}>) {
  const [state, formAction, pending] = useActionState(action, null);

  useEffect(() => {
    if (state?.ok) onDone(state);
  }, [state, onDone]);

  return (
    <Modal show onHide={onCancel} aria-labelledby="action-dialog-title">
      <form
        onSubmit={(event) => {
          // A form `action` resets its fields, which would lose them on a refusal.
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          startTransition(() => formAction(form));
        }}
      >
        {Object.entries(hidden).map(([name, value]) => (
          <input key={name} type="hidden" name={name} value={value} />
        ))}
        <ModalHeader closeButton>
          <ModalTitle id="action-dialog-title" className={styles.title}>
            {title}
          </ModalTitle>
          {subject && <span className={styles.subject}>{subject}</span>}
        </ModalHeader>
        <ModalBody className={styles.body}>
          {children}
          <div>
            <FormLabel htmlFor="action-note">
              Note <span className="text-muted">optional</span>
            </FormLabel>
            <FormControl
              id="action-note"
              name="note"
              placeholder={notePlaceholder}
            />
          </div>
          {state?.ok === false && (
            <Alert variant="danger" className="mb-0">
              {state.detail}
            </Alert>
          )}
        </ModalBody>
        <ModalFooter>
          <Button variant="outline-secondary" onClick={onCancel}>
            Cancel
          </Button>
          <Button
            type="submit"
            variant={danger ? 'danger' : 'primary'}
            disabled={pending}
          >
            {submit}
          </Button>
        </ModalFooter>
      </form>
    </Modal>
  );
}
