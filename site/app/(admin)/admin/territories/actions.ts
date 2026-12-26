'use server';

import {
  searchTerritories,
  territoryOption,
  type TerritoryOption,
} from '@/lib/cadre/territories';

export type { TerritoryOption };

export async function searchTerritoriesAction(
  q: string,
): Promise<TerritoryOption[]> {
  return (await searchTerritories(q)).map(territoryOption);
}
