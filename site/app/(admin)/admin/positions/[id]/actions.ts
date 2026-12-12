'use server';

import { attempt, type ActionResult } from '@/lib/admin/actions';
import { writePosition } from '@/lib/cadre/positions';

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
