'use server';

import {
  attempt,
  formId,
  formText,
  type ActionResult,
} from '@/lib/admin/actions';
import { writeBody } from '@/lib/cadre/bodies';

/** Align a body to the picked type, or leave it unaligned on an empty one. */
export async function setBodyTypeAction(form: FormData): Promise<ActionResult> {
  return attempt(async () => {
    await writeBody(
      formId(form),
      { body_type_code: formText(form, 'value') || null },
      formText(form, 'note'),
    );
  });
}

/** Move a body to the picked territory. */
export async function setBodyTerritoryAction(
  form: FormData,
): Promise<ActionResult> {
  return attempt(async () => {
    await writeBody(
      formId(form),
      { territory: { namespace: 'ep', key: formText(form, 'value') } },
      formText(form, 'note'),
    );
  });
}
