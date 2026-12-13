'use server';

import {
  attempt,
  formId,
  formText,
  type ActionResult,
} from '@/lib/admin/actions';
import { bodyHref } from '@/lib/admin/paths';
import { createBody, searchBodies } from '@/lib/cadre/bodies';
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

/** Create a body with the form's name and territory, and point at its new page. */
export async function createBodyAction(form: FormData): Promise<ActionResult> {
  return attempt(
    async () => {
      const body = await createBody(
        formText(form, 'name'),
        formId(form, 'territory'),
        formText(form, 'note'),
      );
      return { href: bodyHref(body.id) };
    },
    { refreshPage: false },
  );
}
