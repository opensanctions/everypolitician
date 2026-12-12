'use server';

import { attempt, type ActionResult } from '@/lib/admin/actions';
import {
  createJob,
  rotateMySecret,
  rotateSecret,
  writeAccount,
} from '@/lib/cadre/accounts';

function text(form: FormData, key: string): string {
  return String(form.get(key) ?? '').trim();
}

function id(form: FormData): number {
  return Number(form.get('id'));
}

function roles(form: FormData): string[] {
  return form.getAll('role').map(String);
}

export async function createJobAction(
  _: ActionResult,
  form: FormData,
): Promise<ActionResult> {
  return attempt(
    async () =>
      (await createJob(text(form, 'name'), roles(form), text(form, 'note')))
        .secret,
  );
}

export async function setRolesAction(
  _: ActionResult,
  form: FormData,
): Promise<ActionResult> {
  return attempt(async () => {
    await writeAccount(id(form), { roles: roles(form) }, text(form, 'note'));
  });
}

export async function setDisabledAction(
  _: ActionResult,
  form: FormData,
): Promise<ActionResult> {
  const disabled = form.get('disabled') === 'true';
  return attempt(async () => {
    await writeAccount(id(form), { disabled }, text(form, 'note'));
  });
}

export async function rotateSecretAction(
  _: ActionResult,
  form: FormData,
): Promise<ActionResult> {
  return attempt(() => rotateSecret(id(form), text(form, 'note')));
}

export async function rotateMySecretAction(
  _: ActionResult,
  form: FormData,
): Promise<ActionResult> {
  // Nothing on the page changes, and run locally the old secret was the one this
  // request came with: a refresh would sign out before the new one is shown.
  return attempt(() => rotateMySecret(text(form, 'note')), {
    refreshPage: false,
  });
}
