'use client';

import { useState } from 'react';
import { Button } from 'react-bootstrap';
import { Plus } from 'react-bootstrap-icons';

import {
  createBodyAction,
  searchBodiesAction,
} from '@/app/(admin)/admin/bodies/actions';
import type { TerritoryOption } from '@/app/(admin)/admin/territories/actions';
import CreateDialog from '@/components/admin/CreateDialog';
import { useSearch } from '@/components/admin/useSearch';
import { bodyHref } from '@/lib/admin/paths';

function NewBodyDialog({
  territory,
  onClose,
}: {
  territory: TerritoryOption | null;
  onClose: () => void;
}) {
  const name = useSearch(searchBodiesAction);
  return (
    <CreateDialog
      title="New body"
      noun="body"
      name={name}
      matches={name.hits.map((b) => ({
        key: String(b.id),
        href: bodyHref(b.id),
        code: b.body_type_code,
        label: b.label,
        detail: b.territory,
        muted: b.status !== 'active',
      }))}
      territory={territory}
      notePlaceholder="Where the body was found"
      action={createBodyAction}
      onClose={onClose}
    />
  );
}

/**
 * Create a body from a name and a territory, and open its page to set the rest.
 *
 * `territory` starts the dialog's territory, such as the one the list is filtered by.
 */
export default function NewBodyButton({
  territory,
}: {
  territory: TerritoryOption | null;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button size="sm" variant="primary" onClick={() => setOpen(true)}>
        <Plus aria-hidden="true" />
        New body
      </Button>
      {open && (
        <NewBodyDialog territory={territory} onClose={() => setOpen(false)} />
      )}
    </>
  );
}
