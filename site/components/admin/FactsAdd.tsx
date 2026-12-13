'use client';

import { useState } from 'react';
import { Button } from 'react-bootstrap';
import { Plus } from 'react-bootstrap-icons';

import Dialog from '@/components/admin/Dialog';
import FactsAddForm from '@/components/admin/FactsAddForm';
import type { FactResource } from '@/lib/cadre/facts';
import type { FactProperty, Language, RecordRef } from '@/lib/cadre/types';

/** Open the facts form for one resource in a dialog, from its facts tab. */
export default function FactsAdd({
  resource,
  subject,
  ...form
}: {
  resource: FactResource;
  subject: string;
  records: RecordRef[];
  properties: FactProperty[];
  languages: Language[];
}) {
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);
  return (
    <>
      <Button size="sm" variant="primary" onClick={() => setOpen(true)}>
        <Plus aria-hidden="true" />
        Add facts…
      </Button>
      {open && (
        <Dialog title="Add facts" subject={subject} size="xl" onHide={close}>
          <FactsAddForm
            {...form}
            layout="dialog"
            resource={resource}
            onDone={close}
            onCancel={close}
          />
        </Dialog>
      )}
    </>
  );
}
