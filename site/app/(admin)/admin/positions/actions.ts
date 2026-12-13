'use server';

import {
  attempt,
  formId,
  formText,
  type ActionResult,
} from '@/lib/admin/actions';
import { positionHref } from '@/lib/admin/paths';
import { labelsFor } from '@/lib/cadre/labels';
import { createPosition, searchPositions } from '@/lib/cadre/positions';
import type { PositionHit, TerritoryDetail } from '@/lib/cadre/types';

/** A position as a list of matches shows it, with its territory's code and label. */
export type PositionOption = Pick<
  PositionHit,
  'id' | 'label' | 'position_type_code' | 'status'
> & { territory?: Pick<TerritoryDetail, 'code' | 'label'> };

export async function searchPositionsAction(
  q: string,
): Promise<PositionOption[]> {
  const hits = await searchPositions(q);
  const { territories } = await labelsFor({
    territories: hits.map((p) => p.territory_id),
  });
  return hits.map(({ id, label, position_type_code, status, territory_id }) => {
    const territory = territories.get(territory_id);
    return {
      id,
      label,
      position_type_code,
      status,
      territory: territory && { code: territory.code, label: territory.label },
    };
  });
}

/** Create a position with the form's name and territory, and point at its new page. */
export async function createPositionAction(
  form: FormData,
): Promise<ActionResult> {
  return attempt(
    async () => {
      const position = await createPosition(
        formText(form, 'name'),
        formId(form, 'territory'),
        formText(form, 'note'),
      );
      return { href: positionHref(position.id) };
    },
    { refreshPage: false },
  );
}
