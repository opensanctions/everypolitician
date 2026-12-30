'use server';

import {
  attempt,
  formId,
  formText,
  type ActionResult,
} from '@/lib/admin/actions';
import { positionHref } from '@/lib/admin/paths';
import { viewHref } from '@/lib/admin/view';
import { createTenure, deleteTenure } from '@/lib/cadre/tenures';

/**
 * Add the picked person as a holder of a position, and point at the new tenure.
 *
 * The tenure starts without dates, which are facts added in its dialog, so the
 * result's `href` opens it on the position's holders.
 */
export async function createTenureAction(
  form: FormData,
): Promise<ActionResult> {
  const position = formId(form);
  return attempt(async () => {
    const tenure = await createTenure(
      formId(form, 'value'),
      position,
      formText(form, 'note'),
    );
    const holders = `${positionHref(position)}holders/`;
    return { href: viewHref(holders, { tenure: tenure.id }) };
  });
}

/** Delete a tenure by id, with the note. */
export async function deleteTenureAction(
  form: FormData,
): Promise<ActionResult> {
  return attempt(() => deleteTenure(formId(form), formText(form, 'note')));
}
