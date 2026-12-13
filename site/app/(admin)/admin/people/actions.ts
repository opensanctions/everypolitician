'use server';

import { searchPersons } from '@/lib/cadre/persons';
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
