'use client';

import { useState } from 'react';
import { Button } from 'react-bootstrap';
import { Plus } from 'react-bootstrap-icons';

import {
  createPositionAction,
  searchPositionsAction,
} from '@/app/(admin)/admin/positions/actions';
import type { TerritoryOption } from '@/app/(admin)/admin/territories/actions';
import CreateDialog from '@/components/admin/CreateDialog';
import { useSearch } from '@/components/admin/useSearch';
import { positionHref } from '@/lib/admin/paths';

function NewPositionDialog({
  territory,
  onClose,
}: {
  territory: TerritoryOption | null;
  onClose: () => void;
}) {
  const name = useSearch(searchPositionsAction);
  return (
    <CreateDialog
      title="New position"
      noun="position"
      name={name}
      matches={name.hits.map((p) => ({
        key: String(p.id),
        href: positionHref(p.id),
        code: p.territory?.code,
        label: p.label,
        detail: p.position_type_code ?? 'not aligned',
        muted: p.status !== 'active',
      }))}
      territory={territory}
      notePlaceholder="Where the position was found"
      action={createPositionAction}
      onClose={onClose}
    />
  );
}

/**
 * Create a position from a name and a territory, and open its page to align it.
 *
 * `territory` starts the dialog's territory, such as the one the list is filtered by.
 */
export default function NewPositionButton({
  territory,
}: {
  territory: TerritoryOption | null;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button size="sm" variant="primary" onClick={() => setOpen(true)}>
        <Plus aria-hidden="true" />
        New position
      </Button>
      {open && (
        <NewPositionDialog
          territory={territory}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}
