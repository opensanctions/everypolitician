'use client';

import { useState } from 'react';

import { writeFactsAction } from '@/app/(admin)/admin/facts/actions';
import ActionForm from '@/components/admin/ActionForm';
import FactsForm, { useFactRows } from '@/components/admin/FactsForm';
import type { FactResource } from '@/lib/cadre/facts';
import { formatCount } from '@/lib/cadre/format';
import type { FactProperty, Language, RecordRef } from '@/lib/cadre/types';

/**
 * Add several facts to one of a resource's records in one write.
 *
 * The rows share a source and rank, as values looked up together usually do.
 * Property and lang suggest what cadre accepts; anything else is cadre's to refuse,
 * and a refusal rejects every row. After a write the form starts over empty, for
 * the next facts.
 */
export default function FactsAddForm({
  layout,
  resource,
  records,
  properties,
  languages,
  onDone,
  onCancel,
}: {
  layout: React.ComponentProps<typeof ActionForm>['layout'];
  resource: FactResource;
  records: RecordRef[];
  properties: FactProperty[];
  languages: Language[];
  onDone?: () => void;
  onCancel?: () => void;
}) {
  const rows = useFactRows();
  const [written, setWritten] = useState(0);
  return (
    <ActionForm
      key={written}
      layout={layout}
      submit={`Add ${formatCount(rows.ids.length, 'fact')}`}
      notePlaceholder="How these were found"
      hidden={{ resource }}
      action={writeFactsAction}
      onDone={() => {
        rows.reset();
        setWritten(written + 1);
        onDone?.();
      }}
      onCancel={onCancel}
    >
      <FactsForm
        rows={rows}
        records={records}
        properties={properties}
        languages={languages}
      />
    </ActionForm>
  );
}
