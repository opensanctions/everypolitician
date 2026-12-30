'use server';

import {
  attempt,
  formId,
  formText,
  type ActionResult,
} from '@/lib/admin/actions';
import { POSITIONS_PATH, positionHref } from '@/lib/admin/paths';
import { deleteResource, mergeResources } from '@/lib/cadre/client';
import {
  createPositionPage,
  writePositionPage,
} from '@/lib/cadre/positionPages';
import { writePosition } from '@/lib/cadre/positions';
import type { PageStatus } from '@/lib/cadre/types';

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

/** Set the state or organisation a diplomat is accredited to, or none on an empty pick. */
export async function setPositionReceivingAction(
  form: FormData,
): Promise<ActionResult> {
  const receiving = formText(form, 'value');
  return attempt(async () => {
    await writePosition(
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

/** Put a position in the picked body, or in none on an empty pick. */
export async function setPositionBodyAction(
  form: FormData,
): Promise<ActionResult> {
  const body = formText(form, 'value');
  return attempt(async () => {
    await writePosition(
      formId(form),
      { body: body ? { namespace: 'ep', key: body } : null },
      formText(form, 'note'),
    );
  });
}

/** Merge two positions into the one with the lower id, and go to its page. */
export async function mergePositionsAction(
  form: FormData,
): Promise<ActionResult> {
  return attempt(async () => {
    const ids = [formId(form, 'kept'), formId(form, 'gone')];
    const survivor = await mergeResources(
      '/positions',
      ids,
      formText(form, 'note'),
    );
    return { href: positionHref(survivor) };
  });
}

/** Delete a position and go to the list it was in. */
export async function deletePositionAction(
  form: FormData,
): Promise<ActionResult> {
  return attempt(
    async () => {
      await deleteResource('/positions', formId(form), formText(form, 'note'));
      return { href: POSITIONS_PATH };
    },
    { refreshPage: false },
  );
}

/** Queue a URL that may describe this position, with how it was found. */
export async function createPositionPageAction(
  form: FormData,
): Promise<ActionResult> {
  return attempt(async () => {
    await createPositionPage(
      formId(form),
      {
        url: formText(form, 'url'),
        method: formText(form, 'method') || null,
      },
      formText(form, 'note'),
    );
  });
}

/** Correct a page's URL, method or status. */
export async function writePositionPageAction(
  form: FormData,
): Promise<ActionResult> {
  return attempt(async () => {
    await writePositionPage(
      formId(form),
      formId(form, 'page_id'),
      {
        url: formText(form, 'url'),
        method: formText(form, 'method') || null,
        status: formText(form, 'status') as PageStatus,
      },
      formText(form, 'note'),
    );
  });
}

/** Mark a page as not describing this position, which keeps it out of the queue. */
export async function rejectPositionPageAction(
  form: FormData,
): Promise<ActionResult> {
  return attempt(async () => {
    await writePositionPage(
      formId(form),
      formId(form, 'page_id'),
      { status: 'rejected' },
      formText(form, 'note'),
    );
  });
}
