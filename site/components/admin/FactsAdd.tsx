'use client';

import { useState } from 'react';
import { Button, FormControl, FormLabel, FormSelect } from 'react-bootstrap';
import { Plus, XLg } from 'react-bootstrap-icons';

import { writeFactsAction } from '@/app/(admin)/admin/facts/actions';
import ActionDialog from '@/components/admin/ActionDialog';
import Combobox, { type ComboOption } from '@/components/admin/Combobox';
import type { FactResource } from '@/lib/cadre/facts';
import type {
  FactProperty,
  Language,
  Rank,
  RecordRef,
} from '@/lib/cadre/types';
import styles from '@/styles/admin/FactsAdd.module.scss';

/** The ranks a person picks for what they add; `deprecated` is the row action's. */
const RANKS: readonly Rank[] = [
  'authority',
  'media',
  'web',
  'research',
  'unsourced',
];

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
  const [rows, setRows] = useState([0]);
  const close = () => {
    setOpen(false);
    setRows([0]);
  };
  // cadre's own record first: facts added by hand belong there unless a source's
  // record is meant.
  const names = records
    .map(({ namespace, key }) => `${namespace}/${key}`)
    .sort((a, b) => Number(b.startsWith('ep/')) - Number(a.startsWith('ep/')));
  const propertyOptions = properties.map((p) => ({
    value: p.name,
    detail: p.format ?? p.type,
  }));
  const languageOptions = languages.map((l) => ({
    value: l.code,
    detail: l.label,
  }));
  const count = rows.length === 1 ? '1 fact' : `${rows.length} facts`;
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
          <div className={styles.shared}>
            <div>
              <FormLabel htmlFor="facts-source">Source URL</FormLabel>
              <FormControl
                id="facts-source"
                name="source_url"
                type="url"
                placeholder="https://…"
              />
            </div>
            <div>
              <FormLabel htmlFor="facts-rank">Rank</FormLabel>
              <FormSelect id="facts-rank" name="rank" defaultValue="research">
                {RANKS.map((rank) => (
                  <option key={rank}>{rank}</option>
                ))}
              </FormSelect>
            </div>
            <div>
              <FormLabel htmlFor="facts-record">Record</FormLabel>
              <FormSelect
                id="facts-record"
                name="record"
                className="font-monospace"
              >
                {names.map((record) => (
                  <option key={record}>{record}</option>
                ))}
              </FormSelect>
            </div>
          </div>
          <div className={styles.rows}>
            <span className={styles.head}>Property</span>
            <span className={styles.head}>Value</span>
            <span className={styles.head}>Lang</span>
            <span />
            {rows.map((row, i) => (
              <FactRow
                key={row}
                n={i + 1}
                properties={propertyOptions}
                languages={languageOptions}
                onRemove={
                  rows.length > 1
                    ? () => setRows(rows.filter((r) => r !== row))
                    : undefined
                }
              />
            ))}
          </div>
          <div>
            <Button
              size="sm"
              variant="outline-secondary"
              onClick={() => setRows([...rows, Math.max(...rows) + 1])}
            >
              <Plus aria-hidden="true" />
              Add row
            </Button>
          </div>
        </ActionDialog>
      )}
    </>
  );
}

function FactRow({
  n,
  properties,
  languages,
  onRemove,
}: {
  n: number;
  properties: ComboOption[];
  languages: ComboOption[];
  onRemove?: () => void;
}) {
  return (
    <>
      <Combobox
        name="property"
        label={`Property ${n}`}
        options={properties}
        showDetail
      />
      <FormControl
        name="value"
        aria-label={`Value ${n}`}
        placeholder="As the source gives it"
      />
      <Combobox
        name="lang"
        label={`Lang ${n}`}
        options={languages}
        placeholder="mul"
      />
      <Button
        variant="link"
        size="sm"
        aria-label={`Remove row ${n}`}
        title="Remove row"
        disabled={!onRemove}
        onClick={onRemove}
      >
        <XLg aria-hidden="true" />
      </Button>
    </>
  );
}
