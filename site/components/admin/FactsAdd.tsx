'use client';

import { useState } from 'react';
import { Button } from 'react-bootstrap';
import { Plus } from 'react-bootstrap-icons';

import { writeFactsAction } from '@/app/(admin)/admin/facts/actions';
import ActionDialog from '@/components/admin/ActionDialog';
import FactsForm, { useFactRows } from '@/components/admin/FactsForm';
import type { FactResource } from '@/lib/cadre/facts';
import type { FactProperty, Language, RecordRef } from '@/lib/cadre/types';

/**
 * Add several facts to one of a resource's records in one write.
 *
 * The rows share a source and rank, as values looked up together usually do.
 * Property and lang suggest what cadre accepts; anything else is cadre's to refuse,
 * and a refusal rejects every row.
 */
export default function FactsAdd({
  resource,
  subject,
  records,
  properties,
  languages,
}: {
  resource: FactResource;
  subject: string;
  records: RecordRef[];
  properties: FactProperty[];
  languages: Language[];
}) {
  const [open, setOpen] = useState(false);
  const rows = useFactRows();
  const close = () => {
    setOpen(false);
    rows.reset();
  };
  const count = rows.ids.length === 1 ? '1 fact' : `${rows.ids.length} facts`;
  return (
    <>
      <Button size="sm" variant="primary" onClick={() => setOpen(true)}>
        <Plus aria-hidden="true" />
        Add facts…
      </Button>
      {open && (
        <ActionDialog
          title="Add facts"
          subject={subject}
          submit={`Add ${count}`}
          size="xl"
          notePlaceholder="How these were found"
          hidden={{ resource }}
          action={writeFactsAction}
          onDone={close}
          onCancel={close}
        >
          <FactsForm
            rows={rows}
            records={records}
            properties={properties}
            languages={languages}
          />
        </ActionDialog>
      )}
    </>
  );
}
