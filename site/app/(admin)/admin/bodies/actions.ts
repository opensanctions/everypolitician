'use server';

import { searchBodies } from '@/lib/cadre/bodies';
import { labelsFor } from '@/lib/cadre/labels';
import type { BodyDetail } from '@/lib/cadre/types';

/** A body as the body picker lists it, with its territory's label. */
export type BodyOption = Pick<
  BodyDetail,
  'id' | 'label' | 'body_type_code' | 'status'
> & { territory?: string };

export async function searchBodiesAction(q: string): Promise<BodyOption[]> {
  const hits = await searchBodies(q);
  const { territories } = await labelsFor({
    territories: hits.map((b) => b.territory_id),
  });
  return hits.map(({ id, label, body_type_code, status, territory_id }) => ({
    id,
    label,
    body_type_code,
    status,
    territory: territories.get(territory_id)?.label,
  }));
}
