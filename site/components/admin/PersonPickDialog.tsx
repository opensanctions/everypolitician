'use client';

import { searchPersonsAction } from '@/app/(admin)/admin/people/actions';
import type { Action } from '@/components/admin/ActionForm';
import PickDialog from '@/components/admin/PickDialog';
import { searchEmpty, useSearch } from '@/components/admin/useSearch';
import type { Done } from '@/lib/admin/actions';

/**
 * Pick a person, searching cadre's index as the user types.
 *
 * Persons are too many to send along, so the list starts empty and fills from the
 * search. The pick goes to `action` as the person's id.
 */
export default function PersonPickDialog({
  title,
  submit,
  notePlaceholder,
  hidden,
  action,
  onDone,
  onClose,
}: {
  title: string;
  submit: string;
  notePlaceholder: string;
  hidden: Record<string, string>;
  action: Action;
  onDone: (done: Done) => void;
  onClose: () => void;
}) {
  const search = useSearch(searchPersonsAction);
  return (
    <PickDialog
      title={title}
      searchLabel="Search persons"
      query={search.query}
      onQuery={search.setQuery}
      options={search.hits.map((p) => ({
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
      empty={searchEmpty(search, 'a name or record key', 'person')}
      submit={submit}
      notePlaceholder={notePlaceholder}
      hidden={hidden}
      action={action}
      onDone={onDone}
      onClose={onClose}
    />
  );
}
