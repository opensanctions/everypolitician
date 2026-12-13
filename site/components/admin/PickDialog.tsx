'use client';

import { useState } from 'react';

import ActionForm, { type Action } from '@/components/admin/ActionForm';
import Dialog from '@/components/admin/Dialog';
import PickList, { type PickOption } from '@/components/admin/PickList';
import SearchInput from '@/components/admin/SearchInput';
import type { Done } from '@/lib/admin/actions';

export type { PickOption };

/**
 * Pick one value for a field from a searchable list, and write it with a note.
 *
 * The caller owns the search: it filters or fetches `options` for `query`. The
 * current value starts picked, and the pick goes to `action` as the form's `value`
 * beside `hidden`. `clear` names an option that writes an empty value, such as
 * "Make top level".
 */
export default function PickDialog({
  title,
  searchLabel,
  query,
  onQuery,
  options,
  current,
  empty,
  clear,
  submit,
  notePlaceholder,
  hidden,
  action,
  onDone,
  onClose,
}: {
  title: string;
  searchLabel: string;
  query: string;
  onQuery: (query: string) => void;
  options: PickOption[];
  current: string | null;
  empty: string;
  clear?: string;
  submit: string;
  notePlaceholder: string;
  hidden: Record<string, string>;
  action: Action;
  onDone?: (done: Done) => void;
  onClose: () => void;
}) {
  const [picked, setPicked] = useState(current);
  const shown: PickOption[] =
    clear && current !== null
      ? [{ key: '', label: clear, muted: true }, ...options]
      : options;
  return (
    <Dialog title={title} size="lg" onHide={onClose}>
      <ActionForm
        layout="dialog"
        submit={submit}
        ready={picked !== null && picked !== current}
        notePlaceholder={notePlaceholder}
        hidden={{ ...hidden, value: picked ?? '' }}
        action={action}
        onDone={onDone ?? onClose}
        onCancel={onClose}
      >
        <SearchInput
          label={searchLabel}
          value={query}
          onChange={onQuery}
          autoFocus
        />
        {shown.length === 0 ? (
          <p className="m-0 text-body-secondary">{empty}</p>
        ) : (
          <PickList
            options={shown}
            picked={picked}
            current={current}
            onPick={setPicked}
          />
        )}
      </ActionForm>
    </Dialog>
  );
}
