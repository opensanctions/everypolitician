import 'server-only';

import { cache } from 'react';

import { cadreFetch, listAll } from '@/lib/cadre/client';
import type {
  PositionType,
  Regime,
  RuleRead,
  TerritoryDetail,
} from '@/lib/cadre/types';

/** Return every regime; the nav's menu and the page share one call per request. */
export const listRegimes = cache(() => listAll<Regime>('/regimes'));

export function getRegime(code: string): Promise<Regime> {
  return cadreFetch<Regime>(`/regimes/${encodeURIComponent(code)}`);
}

export function listRules(regime: string): Promise<RuleRead[]> {
  return listAll<RuleRead>('/rules', { regime });
}

/** Return the position types a regime's rules link, to label those links. */
export function listLinkedTypes(regime: string): Promise<PositionType[]> {
  return listAll<PositionType>('/position-types', { regime });
}

export function getTerritory(id: number): Promise<TerritoryDetail> {
  return cadreFetch<TerritoryDetail>(`/territories/${id}`);
}
