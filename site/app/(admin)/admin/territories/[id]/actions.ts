'use server';

import { attempt, type ActionResult } from '@/lib/admin/actions';
import { writeTerritory } from '@/lib/cadre/territories';
import type { Level, Status } from '@/lib/cadre/types';

function text(form: FormData, key: string): string {
  return String(form.get(key) ?? '').trim();
}

export async function setTerritoryParentAction(
  id: number,
  parentId: number | null,
): Promise<ActionResult> {
  return attempt(async () => {
    await writeTerritory(id, {
      parent:
        parentId === null ? null : { namespace: 'ep', key: String(parentId) },
    });
  });
}

export async function writeTerritoryAction(
  form: FormData,
): Promise<ActionResult> {
  return attempt(async () => {
    await writeTerritory(
      Number(form.get('id')),
      {
        code: text(form, 'code') || null,
        level: text(form, 'level') as Level,
        status: text(form, 'status') as Status,
      },
      text(form, 'note'),
    );
  });
}
