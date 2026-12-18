'use client';

import { useId, useState } from 'react';
import { Button, FormControl, FormLabel, FormSelect } from 'react-bootstrap';
import { Plus, XLg } from 'react-bootstrap-icons';

import Combobox, { type ComboOption } from '@/components/admin/Combobox';
import Hint from '@/components/admin/Hint';
import type {
  FactProperty,
  Language,
  Rank,
  RecordRef,
} from '@/lib/cadre/types';
import styles from '@/styles/admin/FactsForm.module.scss';
import { formatRecord } from '@/lib/cadre/format';

/** The ranks a person picks for what they add; `deprecated` is the row action's. */
const RANKS: readonly Rank[] = [
  'authority',
  'media',
  'web',
  'research',
  'unsourced',
];

/** The rows of a facts form, kept by its owner to count them and start over. */
export type FactRows = {
  ids: number[];
  /** The row added last, whose property field takes focus as it appears. */
  added: number | null;
  add: () => void;
  remove: (id: number) => void;
  reset: () => void;
};

/** Hold the rows of a `FactsForm`, starting with one. */
export function useFactRows(): FactRows {
  const [ids, setIds] = useState([0]);
  const [added, setAdded] = useState<number | null>(null);
  return {
    ids,
    added,
    add: () => {
      const next = Math.max(...ids) + 1;
      setIds([...ids, next]);
      setAdded(next);
    },
    remove: (id) => setIds(ids.filter((r) => r !== id)),
    reset: () => {
      setIds([0]);
      setAdded(null);
    },
  };
}

/**
 * Type several facts for one of a resource's records, sharing a source and rank.
 *
 * The fields of a `writeFactsAction` form, for any dialog or view that adds facts.
 * It is built for typing: the source comes first, Tab runs through each row's
 * property, value and lang, and tabbing on from a filled last row adds the next.
 * A row left without a value is not sent, so the spare row this leaves is harmless.
 */
export default function FactsForm({
  rows,
  records,
  properties,
  languages,
}: {
  rows: FactRows;
  records: RecordRef[];
  properties: FactProperty[];
  languages: Language[];
}) {
  const id = useId();

  // cadre's own record first: facts added by hand belong there unless a source's
  // record is meant.
  const names = records
    .map(formatRecord)
    .sort((a, b) => Number(b.startsWith('ep/')) - Number(a.startsWith('ep/')));
  const propertyOptions = properties.map((p) => ({
    value: p.name,
    detail: p.format ?? p.type,
  }));
  const languageOptions = languages.map((l) => ({
    value: l.code,
    detail: l.label,
  }));
  const last = rows.ids[rows.ids.length - 1];

  return (
    <>
      <div className={styles.shared}>
        <div>
          <FormLabel htmlFor={`${id}-source`}>Source URL</FormLabel>
          <FormControl
            id={`${id}-source`}
            name="source_url"
            type="url"
            placeholder="https://…"
            data-autofocus
          />
        </div>
        <div>
          <FormLabel htmlFor={`${id}-rank`}>Rank</FormLabel>
          <FormSelect id={`${id}-rank`} name="rank" defaultValue="research">
            {RANKS.map((rank) => (
              <option key={rank}>{rank}</option>
            ))}
          </FormSelect>
        </div>
        <div>
          <FormLabel htmlFor={`${id}-record`}>Record</FormLabel>
          <FormSelect
            id={`${id}-record`}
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
        <span className="small text-body-secondary">Property</span>
        <span className="small text-body-secondary">Value</span>
        <span className="small text-body-secondary">Lang</span>
        <span />
        {rows.ids.map((row, i) => (
          <FactRow
            key={row}
            n={i + 1}
            added={row === rows.added}
            properties={propertyOptions}
            languages={languageOptions}
            onTabOut={row === last ? rows.add : undefined}
            onRemove={rows.ids.length > 1 ? () => rows.remove(row) : undefined}
          />
        ))}
      </div>
      <div>
        <Button size="sm" variant="outline-secondary" onClick={rows.add}>
          <Plus aria-hidden="true" />
          Add row
        </Button>
      </div>
    </>
  );
}

function FactRow({
  n,
  added,
  properties,
  languages,
  onTabOut,
  onRemove,
}: {
  n: number;
  /** Added by the user just now, so typing continues in it. */
  added: boolean;
  properties: ComboOption[];
  languages: ComboOption[];
  /** Called on Tab out of the row's lang when the row is filled in. */
  onTabOut?: () => void;
  onRemove?: () => void;
}) {
  return (
    <div
      className={styles.row}
      onKeyDown={(e) => {
        const target = e.target as HTMLInputElement;
        if (e.key !== 'Tab' || e.shiftKey || target.name !== 'lang') return;
        if (!onTabOut) return;
        const filled = ['property', 'value'].some((name) =>
          e.currentTarget
            .querySelector<HTMLInputElement>(`input[name="${name}"]`)
            ?.value.trim(),
        );
        if (!filled) return;
        e.preventDefault();
        onTabOut();
      }}
    >
      <Combobox
        name="property"
        label={`Property ${n}`}
        options={properties}
        showDetail
        autoFocus={added}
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
      <Hint text="Remove row">
        <Button
          variant="link"
          size="sm"
          aria-label={`Remove row ${n}`}
          tabIndex={-1}
          disabled={!onRemove}
          onClick={onRemove}
        >
          <XLg aria-hidden="true" />
        </Button>
      </Hint>
    </div>
  );
}
