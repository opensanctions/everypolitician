'use client';

import { useRouter } from 'next/navigation';
import { useRef, useState } from 'react';
import { Button } from 'react-bootstrap';
import { Plus } from 'react-bootstrap-icons';

import { searchPersonsAction } from '@/app/(admin)/admin/people/actions';
import { createTenureAction } from '@/app/(admin)/admin/tenures/actions';
import PickDialog from '@/components/admin/PickDialog';
import { useSearch } from '@/components/admin/useSearch';
import { positionHref } from '@/lib/admin/paths';
import { viewHref } from '@/lib/admin/view';

/**
 * Add a holder to a position: pick the person, and a tenure is made for them.
 *
 * The new tenure opens straight away, since its dates are facts added there.
 */
export default function HolderAdd({ positionId }: { positionId: number }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const created = useRef<string>(undefined);
  const { query, setQuery, hits, searching } = useSearch(searchPersonsAction);
  const q = query.trim();
  const empty = !q
    ? 'Start typing a name or record key.'
    : searching
      ? 'Searching…'
      : 'No person matches.';
  return (
    <>
      <Button
        size="sm"
        variant="outline-secondary"
        onClick={() => setOpen(true)}
      >
        <Plus aria-hidden="true" />
        Add holder…
      </Button>
      {open && (
        <PickDialog
          title="Add holder"
          searchLabel="Search persons"
          query={query}
          onQuery={setQuery}
          options={hits.map((p) => ({
            key: String(p.id),
            label: p.label ?? `Person #${p.id}`,
            detail: [
              p.birth_date && `born ${p.birth_date}`,
              p.status !== 'active' && p.status,
            ]
              .filter(Boolean)
              .join(', '),
            muted: p.status !== 'active',
          }))}
          current={null}
          empty={empty}
          submit="Add holder"
          onPick={async (key) => {
            const result = await createTenureAction(positionId, Number(key));
            if (result?.ok) {
              const holders = `${positionHref(positionId)}holders/`;
              created.current = viewHref(holders, { tenure: result.tenure });
            }
            return result;
          }}
          onClose={() => {
            // Closing hands focus back to the button; the tenure opens after, so
            // its dialog keeps the focus it gives its first field.
            setOpen(false);
            if (created.current) router.push(created.current);
            created.current = undefined;
          }}
        />
      )}
    </>
  );
}
