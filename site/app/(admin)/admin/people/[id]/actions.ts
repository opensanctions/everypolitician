'use server';

import {
  attempt,
  formId,
  formText,
  type ActionResult,
} from '@/lib/admin/actions';
import { PERSONS_PATH, personHref } from '@/lib/admin/paths';
import { deleteResource, mergeResources } from '@/lib/cadre/client';
import {
  PERSON_DECISIONS,
  decidePerson,
  type PersonDecision,
} from '@/lib/cadre/persons';

/** Take a removal decision about a person, or lift one, from the Remove dialog. */
export async function decidePersonAction(
  form: FormData,
): Promise<ActionResult> {
  const decision = formText(form, 'decision') as PersonDecision;
  if (!PERSON_DECISIONS.includes(decision)) {
    throw new Error(`Unknown removal decision: ${decision}`);
  }
  return attempt(() =>
    decidePerson(formId(form), decision, formText(form, 'note')),
  );
}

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

/** Delete a person and go to the list it was in. */
export async function deletePersonAction(
  form: FormData,
): Promise<ActionResult> {
  return attempt(
    async () => {
      await deleteResource('/persons', formId(form), formText(form, 'note'));
      return { href: PERSONS_PATH };
    },
    { refreshPage: false },
  );
}
