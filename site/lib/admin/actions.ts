import 'server-only';

import { refresh } from 'next/cache';

import { CadreError } from '@/lib/cadre/errors';
import { parseRecord } from '@/lib/cadre/format';
import type { RecordRef } from '@/lib/cadre/types';

/** What a write hands back to its dialog: a secret to show once, or where to go next. */
export type Done = { secret?: string; href?: string };

/** The outcome a dialog shows: done, or cadre's refusal as its sentence. */
export type ActionResult =
  ({ ok: true } & Done) | { ok: false; detail: string };

/**
 * Run a server action's write to cadre and say how it went.
 *
 * cadre's refusals come back as its sentence for the dialog to show; any other
 * error is thrown. On success the page is refreshed, unless told not to.
 */
export async function attempt(
  write: () => Promise<Done | void>,
  { refreshPage = true } = {},
): Promise<ActionResult> {
  try {
    const done = await write();
    if (refreshPage) refresh();
    return { ok: true, ...done };
  } catch (error) {
    if (error instanceof CadreError) return { ok: false, detail: error.detail };
    throw error;
  }
}

/** Read a form field's text, trimmed; an absent field is empty. */
export function formText(form: FormData, key: string): string {
  return String(form.get(key) ?? '').trim();
}

/** Read a form field holding a resource's id, such as the hidden `id` of a dialog. */
export function formId(form: FormData, key = 'id'): number {
  return Number(form.get(key));
}

/** Read the `record` field, a record as its select offered it. */
export function formRecord(form: FormData): RecordRef {
  return parseRecord(formText(form, 'record'));
}
