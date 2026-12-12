'use server';

import { refresh } from 'next/cache';

import {
  createJob,
  rotateMySecret,
  rotateSecret,
  updateAccount,
} from '@/lib/cadre/accounts';
import { CadreError } from '@/lib/cadre/errors';

/** The outcome a dialog shows: done, with a secret to show once, or cadre's refusal. */
export type ActionResult =
  { ok: true; secret?: string } | { ok: false; detail: string } | null;

async function attempt(
  write: () => Promise<string | void>,
): Promise<ActionResult> {
  try {
    const secret = (await write()) || undefined;
    refresh();
    return { ok: true, secret };
  } catch (error) {
    if (error instanceof CadreError) return { ok: false, detail: error.detail };
    throw error;
  }
}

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

export async function saveRolesAction(
  _: ActionResult,
  form: FormData,
): Promise<ActionResult> {
  return attempt(async () => {
    await updateAccount(id(form), { roles: roles(form) }, text(form, 'note'));
  });
}

export async function setDisabledAction(
  _: ActionResult,
  form: FormData,
): Promise<ActionResult> {
  const disabled = form.get('disabled') === 'true';
  return attempt(async () => {
    await updateAccount(id(form), { disabled }, text(form, 'note'));
  });
}

export async function rotateAction(
  _: ActionResult,
  form: FormData,
): Promise<ActionResult> {
  return attempt(() => rotateSecret(id(form), text(form, 'note')));
}

export async function rotateMineAction(
  _: ActionResult,
  form: FormData,
): Promise<ActionResult> {
  return attempt(() => rotateMySecret(text(form, 'note')));
}
