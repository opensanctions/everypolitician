import 'server-only';

import { cadreFetch, cadreShared } from '@/lib/cadre/client';
import { getTerritoryByCode } from '@/lib/cadre/labels';
import type {
  FactProperty,
  FactsRead,
  FactsWrite,
  Language,
  RecordRef,
  TerritoryDetail,
} from '@/lib/cadre/types';

/** A resource whose facts admin edits, as cadre names it in `/facts/_properties`. */
export type FactResource =
  'body' | 'position' | 'person' | 'territory' | 'tenure';

const PATHS: Record<FactResource, string> = {
  body: '/bodies',
  position: '/positions',
  person: '/persons',
  territory: '/territories',
  tenure: '/tenures',
};

/** What a facts table needs to show values by their property's type. */
export type FactValues = {
  /** Each property's FollowTheMoney type, by property name. */
  types: Record<string, string>;
  /** Each property's label, by property name. */
  labels: Record<string, string>;
  /** Each language's label, by code. */
  languages: Record<string, string>;
  /** The territories the country values name, by code; a code none has is absent. */
  territories: Record<string, TerritoryDetail>;
};

/** Load what a resource's facts table needs to show its values by type. */
export async function loadFactValues(
  resource: FactResource,
  facts: FactsRead,
): Promise<FactValues> {
  const [listed, langs] = await Promise.all([
    listProperties(resource, { derived: true }),
    listLanguages(),
  ]);
  const types = Object.fromEntries(listed.map((p) => [p.name, p.type]));
  const labels = Object.fromEntries(listed.map((p) => [p.name, p.label]));
  const languages = Object.fromEntries(langs.map((l) => [l.code, l.label]));
  const codes = new Set(
    Object.entries(facts)
      .filter(([property]) => types[property] === 'country')
      .flatMap(([, values]) => values.map((fact) => fact.value)),
  );
  const found = await Promise.all([...codes].map(getTerritoryByCode));
  const territories = Object.fromEntries(
    [...codes]
      .map((code, i) => [code, found[i]] as const)
      .filter((entry): entry is [string, TerritoryDetail] => entry[1] !== null),
  );
  return { types, labels, languages, territories };
}

/** One property's live values on each of two resources, as a merge compares them. */
export type ComparedFacts = { label: string; values: [string[], string[]] };

/**
 * Line up two resources' facts by property, for the comparison before a merge.
 *
 * Every property either side holds is a row, in the order of its label; a value
 * written by several accounts counts once.
 */
export async function listComparedFacts(
  resource: FactResource,
  kept: FactsRead,
  gone: FactsRead,
): Promise<ComparedFacts[]> {
  const listed = await listProperties(resource, { derived: true });
  const labels = new Map(listed.map((p) => [p.name, p.label]));
  const values = (facts: FactsRead, property: string) => [
    ...new Set((facts[property] ?? []).map((fact) => fact.value)),
  ];
  return [...new Set([...Object.keys(kept), ...Object.keys(gone)])]
    .map((property) => ({
      label: labels.get(property) ?? property,
      values: [values(kept, property), values(gone, property)] as [
        string[],
        string[],
      ],
    }))
    .sort((a, b) => a.label.localeCompare(b.label));
}

/** Return the languages a fact's lang may name, by label, for the add dialog to offer. */
export function listLanguages(): Promise<Language[]> {
  return cadreShared<Language[]>('/facts/_languages');
}

/**
 * Return the properties a resource's facts may use, by name, for the add dialog to
 * offer; with `derived`, also those cadre derives, for showing facts by type.
 */
export function listProperties(
  resource: FactResource,
  { derived = false } = {},
): Promise<FactProperty[]> {
  return cadreShared<FactProperty[]>('/facts/_properties', {
    query: { resource, derived: derived || undefined },
  });
}

/**
 * Add facts to one record of a resource, as the signed-in account.
 *
 * Sending a claim the account already holds refreshes its support, which is how a
 * value is deprecated: the claim again, with rank `deprecated`.
 */
export async function writeFacts(
  resource: FactResource,
  record: RecordRef,
  facts: FactsWrite,
  note?: string,
): Promise<void> {
  const path = `/r/${encodeURIComponent(record.namespace)}/${encodeURIComponent(record.key)}`;
  await cadreFetch(`${PATHS[resource]}${path}`, {
    method: 'PATCH',
    body: { facts, audit: note ? { note } : undefined },
  });
}

/** Retire one fact by id, whoever wrote it, with a note for the audit log. */
export async function retireFact(id: number, note?: string): Promise<void> {
  await cadreFetch(`/facts/${id}`, {
    method: 'DELETE',
    query: { note: note || undefined },
  });
}
