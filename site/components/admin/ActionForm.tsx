'use client';

import { useId, useState, useTransition } from 'react';
import { Alert, Button, FormControl, FormLabel } from 'react-bootstrap';

import type { ActionResult, Done } from '@/lib/admin/actions';

export type Action = (form: FormData) => Promise<ActionResult>;

const LAYOUTS = {
  dialog: {
    body: 'modal-body d-flex flex-column gap-3',
    footer: 'modal-footer',
  },
  inline: {
    body: 'd-flex flex-column gap-3',
    footer: 'd-flex justify-content-end gap-2 mt-3',
  },
};

/**
 * Ask for one write to cadre in a form, with a note for the audit log.
 *
 * Every admin write goes through one: its fields, the note, and a server action
 * run through `attempt`. cadre's refusal shows as its sentence below the fields;
 * on success `onDone` gets what the write handed back. `layout="dialog"` fills a
 * `Dialog`'s body and footer; `inline` sits inside a larger view. The submit button
 * waits for `ready`, such as a pick that differs from the current value.
 */
export default function ActionForm({
  layout,
  submit,
  danger = false,
  ready = true,
  notePlaceholder,
  hidden = {},
  action,
  onDone,
  onCancel,
  children,
}: React.PropsWithChildren<{
  layout: keyof typeof LAYOUTS;
  submit: string;
  danger?: boolean;
  ready?: boolean;
  notePlaceholder: string;
  hidden?: Record<string, string>;
  action: Action;
  onDone: (done: Done) => void;
  /** Show a Cancel button beside the submit button. */
  onCancel?: () => void;
}>) {
  const [refusal, setRefusal] = useState<string>();
  const [pending, startTransition] = useTransition();
  const noteId = useId();
  const { body, footer } = LAYOUTS[layout];

  return (
    <form
      onSubmit={(event) => {
        // A form `action` resets its fields, which would lose them on a refusal.
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        startTransition(async () => {
          const result = await action(form);
          if (result.ok) {
            setRefusal(undefined);
            onDone(result);
          } else setRefusal(result.detail);
        });
      }}
    >
      {Object.entries(hidden).map(([name, value]) => (
        <input key={name} type="hidden" name={name} value={value} />
      ))}
      <div className={body}>
        {children}
        <div>
          <FormLabel htmlFor={noteId}>
            Note{' '}
            <span className="ms-1 small text-body-secondary">optional</span>
          </FormLabel>
          <FormControl id={noteId} name="note" placeholder={notePlaceholder} />
        </div>
        {refusal && (
          <Alert variant="danger" className="mb-0">
            {refusal}
          </Alert>
        )}
      </div>
      <div className={footer}>
        {onCancel && (
          <Button variant="outline-secondary" onClick={onCancel}>
            Cancel
          </Button>
        )}
        <Button
          type="submit"
          variant={danger ? 'danger' : 'primary'}
          disabled={pending || !ready}
        >
          {submit}
        </Button>
      </div>
    </form>
  );
}
