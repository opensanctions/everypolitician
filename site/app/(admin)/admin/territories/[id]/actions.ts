'use server';

import {
  attempt,
  formId,
  formText,
  type ActionResult,
} from '@/lib/admin/actions';
import { writeTerritory } from '@/lib/cadre/territories';
import type { Level, Status } from '@/lib/cadre/types';

/** Move a territory below the picked one, or make it a root on an empty pick. */
export async function setTerritoryParentAction(
  form: FormData,
): Promise<ActionResult> {
  const parent = formText(form, 'value');
  return attempt(async () => {
    await writeTerritory(
      formId(form),
      { parent: parent ? { namespace: 'ep', key: parent } : null },
      formText(form, 'note'),
    );
  });
}

export async function writeTerritoryAction(
  form: FormData,
): Promise<ActionResult> {
  return attempt(async () => {
    await writeTerritory(
      formId(form),
      {
        code: formText(form, 'code') || null,
        level: formText(form, 'level') as Level,
        status: formText(form, 'status') as Status,
      },
      formText(form, 'note'),
    );
  });
}
