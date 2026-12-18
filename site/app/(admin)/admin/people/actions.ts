'use server';

import { attempt, formText, type ActionResult } from '@/lib/admin/actions';
import { personHref } from '@/lib/admin/paths';
import { createPerson, searchPersons } from '@/lib/cadre/persons';
import type { PersonHit } from '@/lib/cadre/types';

/** A person as the person picker lists them. */
export type PersonOption = Pick<
  PersonHit,
  'id' | 'label' | 'birth_date' | 'death_date' | 'status'
>;

export async function searchPersonsAction(q: string): Promise<PersonOption[]> {
  const hits = await searchPersons(q);
  return hits.map(({ id, label, birth_date, death_date, status }) => ({
    id,
    label,
    birth_date,
    death_date,
    status,
  }));
}

/** Create a person with the form's name, and point at their new page. */
export async function createPersonAction(
  form: FormData,
): Promise<ActionResult> {
  return attempt(
    async () => {
      const person = await createPerson(
        formText(form, 'name'),
        formText(form, 'note'),
      );
      return { href: personHref(person.id) };
    },
    { refreshPage: false },
  );
}
