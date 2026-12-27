'use server';

import {
  attempt,
  formId,
  formText,
  type ActionResult,
} from '@/lib/admin/actions';
import { BODIES_PATH, bodyHref } from '@/lib/admin/paths';
import { writeBody } from '@/lib/cadre/bodies';
import { deleteResource, mergeResources } from '@/lib/cadre/client';
import { createTerm, deleteTerm } from '@/lib/cadre/terms';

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

/** Set the state or organisation a mission is accredited to, or none on an empty pick. */
export async function setBodyReceivingAction(
  form: FormData,
): Promise<ActionResult> {
  const receiving = formText(form, 'value');
  return attempt(async () => {
    await writeBody(
      formId(form),
      {
        receiving_territory: receiving
          ? { namespace: 'ep', key: receiving }
          : null,
      },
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

/** Merge two bodies into the one with the lower id, and go to its page. */
export async function mergeBodiesAction(form: FormData): Promise<ActionResult> {
  return attempt(async () => {
    const ids = [formId(form, 'kept'), formId(form, 'gone')];
    const survivor = await mergeResources(
      '/bodies',
      ids,
      formText(form, 'note'),
    );
    return { href: bodyHref(survivor) };
  });
}

/** Delete a body and go to the list it was in. */
export async function deleteBodyAction(form: FormData): Promise<ActionResult> {
  return attempt(
    async () => {
      await deleteResource('/bodies', formId(form), formText(form, 'note'));
      return { href: BODIES_PATH };
    },
    { refreshPage: false },
  );
}

/** Keep partial dates at the precision the editor supplied. */
export async function createTermAction(form: FormData): Promise<ActionResult> {
  return attempt(async () => {
    await createTerm(
      formId(form),
      {
        label: formText(form, 'label') || null,
        start_date: formText(form, 'start_date'),
        end_date: formText(form, 'end_date'),
        source_url: formText(form, 'source_url') || null,
      },
      formText(form, 'note'),
    );
  });
}

/** Remove the selected term from this body. */
export async function deleteTermAction(form: FormData): Promise<ActionResult> {
  return attempt(async () => {
    await deleteTerm(
      formId(form),
      formId(form, 'term_id'),
      formText(form, 'note'),
    );
  });
}
