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

/** Make a body part of the picked one, or top level on an empty pick. */
export async function setBodyParentAction(
  form: FormData,
): Promise<ActionResult> {
  const parent = formText(form, 'value');
  return attempt(async () => {
    await writeBody(
      formId(form),
      { parent: parent ? { namespace: 'ep', key: parent } : null },
      formText(form, 'note'),
    );
  });
}
