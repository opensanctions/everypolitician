'use server';

import {
  attempt,
  formId,
  formText,
  type ActionResult,
} from '@/lib/admin/actions';
import { personHref } from '@/lib/admin/paths';
import { mergeResources } from '@/lib/cadre/client';

/** Merge two persons into the one with the lower id, and go to its page. */
export async function mergePersonsAction(
  form: FormData,
): Promise<ActionResult> {
  return attempt(async () => {
    const ids = [formId(form, 'kept'), formId(form, 'gone')];
    const survivor = await mergeResources(
      '/persons',
      ids,
      formText(form, 'note'),
    );
    return { href: personHref(survivor) };
  });
}
