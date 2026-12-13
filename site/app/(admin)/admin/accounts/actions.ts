'use server';

import { updateTag } from 'next/cache';

import {
  attempt,
  formId,
  formText,
  type ActionResult,
} from '@/lib/admin/actions';
import {
  createJob,
  rotateMySecret,
  rotateSecret,
  writeAccount,
} from '@/lib/cadre/accounts';
import { TAGS } from '@/lib/cadre/tags';

function roles(form: FormData): string[] {
  return form.getAll('role').map(String);
}

export async function createJobAction(form: FormData): Promise<ActionResult> {
  return attempt(async () => {
    const name = formText(form, 'name');
    const { secret } = await createJob(
      name,
      roles(form),
      formText(form, 'note'),
    );
    updateTag(TAGS.accountNames);
    return { secret };
  });
}

export async function setRolesAction(form: FormData): Promise<ActionResult> {
  return attempt(async () => {
    await writeAccount(
      formId(form),
      { roles: roles(form) },
      formText(form, 'note'),
    );
  });
}

export async function setDisabledAction(form: FormData): Promise<ActionResult> {
  const disabled = form.get('disabled') === 'true';
  return attempt(async () => {
    await writeAccount(formId(form), { disabled }, formText(form, 'note'));
  });
}

export async function rotateSecretAction(
  form: FormData,
): Promise<ActionResult> {
  return attempt(async () => ({
    secret: await rotateSecret(formId(form), formText(form, 'note')),
  }));
}

export async function rotateMySecretAction(
  form: FormData,
): Promise<ActionResult> {
  // Nothing on the page changes, and run locally the old secret was the one this
  // request came with: a refresh would sign out before the new one is shown.
  return attempt(
    async () => ({ secret: await rotateMySecret(formText(form, 'note')) }),
    { refreshPage: false },
  );
}
