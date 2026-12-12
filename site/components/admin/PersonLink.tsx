import Link from 'next/link';

import Id from '@/components/admin/Id';
import Missing from '@/components/admin/Missing';
import { personHref } from '@/lib/admin/paths';
import type { PersonRead } from '@/lib/cadre/types';

/**
 * Name a person by their label, as a link to their page.
 *
 * A person without a label, or one whose details cadre withholds, links by id.
 */
export default function PersonLink({
  person,
}: {
  person: Pick<PersonRead, 'id' | 'label'>;
}) {
  return (
    <Link href={personHref(person.id)}>
      {person.label ?? (
        <>
          <Missing>no label</Missing> <Id id={person.id} />
        </>
      )}
    </Link>
  );
}
