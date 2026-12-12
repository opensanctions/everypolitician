'use server';

import { attempt, type ActionResult } from '@/lib/admin/actions';
import { writePosition } from '@/lib/cadre/positions';
import { searchTerritories } from '@/lib/cadre/territories';
import type { TerritoryDetail } from '@/lib/cadre/types';

/** A territory as the territory picker lists it. */
export type TerritoryOption = Pick<
  TerritoryDetail,
  'id' | 'code' | 'label' | 'level' | 'status'
>;

export async function setPositionTypeAction(
  id: number,
  code: string | null,
): Promise<ActionResult> {
  return attempt(async () => {
    await writePosition(id, { position_type_code: code });
  });
}

export async function setPositionTerritoryAction(
  id: number,
  territoryId: number,
): Promise<ActionResult> {
  return attempt(async () => {
    await writePosition(id, {
      territory: { namespace: 'ep', key: String(territoryId) },
    });
  });
}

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
