import 'server-only';

import { refresh } from 'next/cache';

import { CadreError } from '@/lib/cadre/errors';

/** The outcome a dialog shows: done, with a secret to show once, or cadre's refusal. */
export type ActionResult =
  { ok: true; secret?: string } | { ok: false; detail: string } | null;

/**
 * Run a server action's write to cadre and say how it went.
 *
 * cadre's refusals come back as its sentence for the dialog to show; any other
 * error is thrown. On success the page is refreshed, unless told not to.
 */
export async function attempt(
  write: () => Promise<string | void>,
  { refreshPage = true } = {},
): Promise<ActionResult> {
  try {
    const secret = (await write()) || undefined;
    if (refreshPage) refresh();
    return { ok: true, secret };
  } catch (error) {
    if (error instanceof CadreError) return { ok: false, detail: error.detail };
    throw error;
  }
}
