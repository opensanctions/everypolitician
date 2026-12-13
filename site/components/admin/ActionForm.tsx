'use client';

import { useId, useState, useTransition } from 'react';
import { Alert, Button, FormControl, FormLabel } from 'react-bootstrap';

import type { ActionResult } from '@/lib/admin/actions';
import styles from '@/styles/admin/ActionDialog.module.scss';

export type Action = (form: FormData) => Promise<ActionResult>;

/**
 * Ask for one write to cadre in a form, with a note for the audit log.
 *
 * `ActionDialog` puts one in a dialog; use it bare where the form sits inside a
 * larger view, such as the tenure dialog's facts. cadre's refusal shows as its
 * sentence below the fields; on success `onDone` gets the result.
 */
export default function ActionForm({
  submit,
  danger = false,
  notePlaceholder,
  hidden = {},
  action,
  onDone,
  onCancel,
  bodyClassName = styles.body,
  footerClassName = styles.footer,
  children,
}: React.PropsWithChildren<{
  submit: string;
  danger?: boolean;
  notePlaceholder: string;
  hidden?: Record<string, string>;
  action: Action;
  onDone: (result: { secret?: string }) => void;
  /** Show a Cancel button beside the submit button. */
  onCancel?: () => void;
  bodyClassName?: string;
  footerClassName?: string;
}>) {
  const [refusal, setRefusal] = useState<string>();
  const [pending, startTransition] = useTransition();
  const noteId = useId();

  return (
    <form
      onSubmit={(event) => {
        // A form `action` resets its fields, which would lose them on a refusal.
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        startTransition(async () => {
          const result = await action(form);
          if (result?.ok) {
            setRefusal(undefined);
            onDone(result);
          } else if (result) setRefusal(result.detail);
        });
      }}
    >
      {Object.entries(hidden).map(([name, value]) => (
        <input key={name} type="hidden" name={name} value={value} />
      ))}
      <div className={bodyClassName}>
        {children}
        <div>
          <FormLabel htmlFor={noteId}>
            Note <span className={styles.optional}>optional</span>
          </FormLabel>
          <FormControl id={noteId} name="note" placeholder={notePlaceholder} />
        </div>
        {refusal && (
          <Alert variant="danger" className="mb-0">
            {refusal}
          </Alert>
        )}
      </div>
      <div className={footerClassName}>
        {onCancel && (
          <Button variant="outline-secondary" onClick={onCancel}>
            Cancel
          </Button>
        )}
        <Button
          type="submit"
          variant={danger ? 'danger' : 'primary'}
          disabled={pending}
        >
          {submit}
        </Button>
      </div>
    </form>
  );
}
