'use server';

import { searchTerritories } from '@/lib/cadre/territories';
import type { TerritoryDetail } from '@/lib/cadre/types';

/** A territory as the territory picker lists it. */
export type TerritoryOption = Pick<
  TerritoryDetail,
  'id' | 'code' | 'label' | 'level' | 'status'
>;

export async function searchTerritoriesAction(
  q: string,
): Promise<TerritoryOption[]> {
  const hits = await searchTerritories(q);
  return hits.map(({ id, code, label, level, status }) => ({
    id,
    code,
    label,
    level,
    status,
  }));
}
