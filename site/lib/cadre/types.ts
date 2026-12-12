import type { components } from '@/lib/cadre/openapi';

type Schemas = components['schemas'];

export type Account = Schemas['Account'];
export type AccountCreate = Schemas['AccountCreate'];
export type AccountCreated = Schemas['AccountCreated'];
export type AccountKind = Schemas['AccountKind'];
export type AccountSecret = Schemas['AccountSecret'];
export type AccountWrite = Schemas['AccountWrite'];
export type ErrorItem = Schemas['ErrorItem'];
export type ErrorResponse = Schemas['ErrorResponse'];
export type Level = Schemas['Level'];
export type PositionType = Schemas['PositionType'];
export type Regime = Schemas['Regime'];
export type RuleLink = Schemas['RuleLink'];
export type RuleRead = Schemas['RuleRead'];
export type Scope = Schemas['Scope'];
export type TerritoryDetail = Schemas['TerritoryDetail'];
