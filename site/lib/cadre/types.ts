import type { components } from '@/lib/cadre/openapi';

type Schemas = components['schemas'];

export type Account = Schemas['Account'];
export type AccountCreate = Schemas['AccountCreate'];
export type AccountCreated = Schemas['AccountCreated'];
export type AccountKind = Schemas['AccountKind'];
export type AccountSecret = Schemas['AccountSecret'];
export type AccountWrite = Schemas['AccountWrite'];
export type BodyDetail = Schemas['BodyDetail'];
export type ErrorItem = Schemas['ErrorItem'];
export type ErrorResponse = Schemas['ErrorResponse'];
export type FactRead = Schemas['FactRead'];
export type FactsRead = Schemas['PositionDetail']['facts'];
export type Level = Schemas['Level'];
export type PositionDetail = Schemas['PositionDetail'];
export type PositionRead = Schemas['PositionRead'];
export type PositionWrite = Schemas['PositionWrite'];
export type PositionType = Schemas['PositionType'];
export type Rank = Schemas['Rank'];
export type RecordRead = Schemas['RecordRead'];
export type Regime = Schemas['Regime'];
export type RuleLink = Schemas['RuleLink'];
export type RuleRead = Schemas['RuleRead'];
export type Scope = Schemas['Scope'];
export type Status = Schemas['Status'];
export type TerritoryDetail = Schemas['TerritoryDetail'];
export type TerritoryHit = Schemas['TerritoryHit'];
