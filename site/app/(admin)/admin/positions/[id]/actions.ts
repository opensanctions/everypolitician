'use server';

import {
  attempt,
  formId,
  formText,
  type ActionResult,
} from '@/lib/admin/actions';
import { writePosition } from '@/lib/cadre/positions';

/** Align a position to the picked type, or send it back to the queue on an empty one. */
export async function setPositionTypeAction(
  form: FormData,
): Promise<ActionResult> {
  return attempt(async () => {
    await writePosition(
      formId(form),
      { position_type_code: formText(form, 'value') || null },
      formText(form, 'note'),
    );
  });
}

/** Link a position to the picked territory. */
export async function setPositionTerritoryAction(
  form: FormData,
): Promise<ActionResult> {
  return attempt(async () => {
    await writePosition(
      formId(form),
      { territory: { namespace: 'ep', key: formText(form, 'value') } },
      formText(form, 'note'),
    );
  });
}
