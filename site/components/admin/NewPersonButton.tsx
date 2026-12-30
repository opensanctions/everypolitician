'use client';

import { useState } from 'react';
import { Button } from 'react-bootstrap';
import { Plus } from 'react-bootstrap-icons';

import {
  createPersonAction,
  searchPersonsAction,
} from '@/app/(admin)/admin/people/actions';
import CreateDialog from '@/components/admin/CreateDialog';
import { useSearch } from '@/components/admin/useSearch';
import { personHref } from '@/lib/admin/paths';

function NewPersonDialog({ onClose }: { onClose: () => void }) {
  const name = useSearch(searchPersonsAction);
  return (
    <CreateDialog
      title="New person"
      noun="person"
      name={name}
      matches={name.hits.map((p) => ({
        key: String(p.id),
        href: personHref(p.id),
        label: p.label ?? `Person #${p.id}`,
        detail: [
          p.birth_date && `born ${p.birth_date}`,
          p.status !== 'active' && p.status,
        ]
          .filter(Boolean)
          .join(', '),
        muted: p.status !== 'active',
      }))}
      notePlaceholder="Where the person was found"
      action={createPersonAction}
      onClose={onClose}
    />
  );
}

/** Create a person from a name, and open their page to add the rest. */
export default function NewPersonButton() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button size="sm" variant="primary" onClick={() => setOpen(true)}>
        <Plus aria-hidden="true" />
        New person
      </Button>
      {open && <NewPersonDialog onClose={() => setOpen(false)} />}
    </>
  );
}
