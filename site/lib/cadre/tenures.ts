import 'server-only';

import { randomUUID } from 'node:crypto';

import { PAGE_SIZE } from '@/lib/admin/view';
import { getMe, listAccountNames } from '@/lib/cadre/accounts';
import { cadreFetch } from '@/lib/cadre/client';
import {
  listLanguages,
  listProperties,
  loadFactValues,
  type FactValues,
} from '@/lib/cadre/facts';
import { labelsFor } from '@/lib/cadre/labels';
import { resourceLoader } from '@/lib/cadre/load';
import { canEditData } from '@/lib/cadre/roles';
import type {
  FactProperty,
  Language,
  PersonDetail,
  PositionDetail,
  TenureDetail,
  TenureRead,
} from '@/lib/cadre/types';

// cadre never lets a client mint its `ep` keys, so a tenure made in the admin is
// created under a key of the admin's own.
const NAMESPACE = 'admin';

/** Return a page of a person's or a position's tenures, in id order, and how many. */
export function listTenures({
  person,
  position,
  offset,
}: {
  person?: number;
  position?: number;
  offset: number;
}): Promise<{ results: TenureRead[]; total: number }> {
  return cadreFetch('/tenures', {
    query: { limit: PAGE_SIZE, offset, person, position },
  });
}

/**
 * Create a tenure of a person in a position, with no dates yet.
 *
 * Returns the tenure cadre answers with: a new one, since without dates it folds
 * into none.
 */
export function createTenure(
  person: number,
  position: number,
  note?: string,
): Promise<TenureDetail> {
  return cadreFetch<TenureDetail>(`/tenures/r/${NAMESPACE}/${randomUUID()}`, {
    method: 'PATCH',
    body: {
      person: { namespace: 'ep', key: String(person) },
      position: { namespace: 'ep', key: String(position) },
      audit: note ? { note } : undefined,
    },
  });
}

/** Delete a tenure by id, with a note for the audit log. */
export async function deleteTenure(id: number, note?: string): Promise<void> {
  await cadreFetch(`/tenures/${id}`, {
    method: 'DELETE',
    query: { note: note || undefined },
  });
}

/** What the tenure dialog shows: the tenure, its ends, and what editing it needs. */
export type TenureView = {
  tenure: TenureDetail;
  person?: PersonDetail;
  position?: PositionDetail;
  /** Account names by id, for the facts' authors. */
  authors: Record<number, string>;
  values: FactValues;
  /** For a data editor: who they are, and what the add form offers. */
  edit: {
    me: number;
    properties: FactProperty[];
    languages: Language[];
  } | null;
};

const loadTenure = resourceLoader<TenureDetail>('/tenures', 'tenure');

/**
 * Load a tenure for its dialog, or nothing when there is no such tenure to show.
 *
 * A list page opens the dialog from its URL, so an id that is gone, as after a
 * delete, closes it rather than failing the page.
 */
export async function loadTenureView(id: string): Promise<TenureView | null> {
  const loaded = await loadTenure(id);
  if ('refused' in loaded) return null;
  const tenure = loaded.item;
  const [labels, me, authors] = await Promise.all([
    labelsFor({
      persons: [tenure.person_id],
      positions: [tenure.position_id],
    }),
    getMe(),
    listAccountNames(),
  ]);
  const [values, properties, languages] = await Promise.all([
    loadFactValues('tenure', tenure.facts),
    canEditData(me) ? listProperties('tenure') : [],
    canEditData(me) ? listLanguages() : [],
  ]);
  const edit = canEditData(me) ? { me: me.id, properties, languages } : null;
  return {
    tenure,
    person:
      tenure.person_id === null
        ? undefined
        : labels.persons.get(tenure.person_id),
    position:
      tenure.position_id === null
        ? undefined
        : labels.positions.get(tenure.position_id),
    authors,
    values,
    edit,
  };
}
