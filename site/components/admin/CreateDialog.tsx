'use client';

import { useRouter } from 'next/navigation';
import { useId, useState } from 'react';
import { FormControl, FormLabel } from 'react-bootstrap';

import type { TerritoryOption } from '@/app/(admin)/admin/territories/actions';
import ActionForm, { type Action } from '@/components/admin/ActionForm';
import Dialog from '@/components/admin/Dialog';
import MatchList, { type MatchOption } from '@/components/admin/MatchList';
import TerritoryField from '@/components/admin/TerritoryField';
import { searchEmpty, type Search } from '@/components/admin/useSearch';

/**
 * Create a resource from its name, and the territory it needs, then open its page.
 *
 * Admin is no reference manager: everything else is set on the page the dialog
 * opens. While the name is typed, what cadre already holds under it is listed, so
 * a duplicate is opened instead of created. `name` is the caller's search on the
 * typed name, and `matches` its hits as links; `territory` asks for a territory,
 * starting from the given one.
 */
export default function CreateDialog({
  title,
  noun,
  name,
  matches,
  territory,
  notePlaceholder,
  action,
  onClose,
}: {
  title: string;
  noun: string;
  name: Search<unknown>;
  matches: MatchOption[];
  territory?: TerritoryOption | null;
  notePlaceholder: string;
  action: Action;
  onClose: () => void;
}) {
  const router = useRouter();
  const nameId = useId();
  const [picked, setPicked] = useState(territory ?? null);
  const needsTerritory = territory !== undefined;
  return (
    <Dialog title={title} size="lg" onHide={onClose}>
      <ActionForm
        layout="dialog"
        submit="Create and open"
        ready={name.query.trim() !== '' && (!needsTerritory || picked !== null)}
        notePlaceholder={notePlaceholder}
        action={action}
        onDone={({ href }) => {
          onClose();
          if (href) router.push(href);
        }}
        onCancel={onClose}
      >
        <div>
          <FormLabel htmlFor={nameId}>Name</FormLabel>
          <FormControl
            id={nameId}
            name="name"
            required
            value={name.query}
            onChange={(e) => name.setQuery(e.target.value)}
            autoComplete="off"
            data-autofocus
          />
        </div>
        {needsTerritory && (
          <TerritoryField value={picked} onChange={setPicked} />
        )}
        <section className="d-flex flex-column gap-2">
          <h2 className="m-0 fs-6 fw-semibold">Already in cadre?</h2>
          {matches.length === 0 ? (
            <p className="m-0 text-body-secondary">
              {searchEmpty(name, 'a name', noun)}
            </p>
          ) : (
            <MatchList matches={matches} />
          )}
        </section>
      </ActionForm>
    </Dialog>
  );
}
