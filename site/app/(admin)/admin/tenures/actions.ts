'use server';

import { attempt, type ActionResult } from '@/lib/admin/actions';
import { createTenure, deleteTenure } from '@/lib/cadre/tenures';

/**
 * Add a person as a holder of a position; on success, says the new tenure's id.
 *
 * The tenure starts without dates, which are facts added in its dialog.
 */
export async function createTenureAction(
  positionId: number,
  personId: number,
): Promise<{ ok: true; tenure: number } | Exclude<ActionResult, { ok: true }>> {
  let tenure = 0;
  const result = await attempt(async () => {
    tenure = (await createTenure(personId, positionId)).id;
  });
  return result?.ok ? { ok: true, tenure } : result;
}

/** Delete a tenure by id, with the note. */
export async function deleteTenureAction(
  form: FormData,
): Promise<ActionResult> {
  const note = String(form.get('note') ?? '').trim();
  return attempt(() => deleteTenure(Number(form.get('id')), note), {
    refreshPage: false,
  });
}
