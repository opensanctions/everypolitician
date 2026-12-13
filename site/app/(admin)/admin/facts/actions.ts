'use server';

import { attempt, type ActionResult } from '@/lib/admin/actions';
import { retireFact, writeFacts, type FactResource } from '@/lib/cadre/facts';
import type { FactsWrite, Rank } from '@/lib/cadre/types';

function text(form: FormData, key: string): string {
  return String(form.get(key) ?? '').trim();
}

function record(form: FormData) {
  const [namespace, ...key] = text(form, 'record').split('/');
  return { namespace, key: key.join('/') };
}

/**
 * Add the dialog's rows as facts of one record, all with the shared source and rank.
 *
 * Rows without a value are skipped, so a spare row the form adds as you type is not
 * sent; any other row goes to cadre as it is, so a missing property or a value
 * that fails cleaning comes back as cadre's refusal.
 */
export async function writeFactsAction(form: FormData): Promise<ActionResult> {
  const sourceUrl = text(form, 'source_url') || null;
  const rank = text(form, 'rank') as Rank;
  const values = form.getAll('value').map(String);
  const langs = form.getAll('lang').map(String);
  const facts: FactsWrite = {};
  form
    .getAll('property')
    .map(String)
    .forEach((raw, i) => {
      const property = raw.trim();
      const value = values[i].trim();
      if (!value) return;
      (facts[property] ??= []).push({
        value,
        lang: langs[i].trim() || null,
        source_url: sourceUrl,
        rank,
      });
    });
  return attempt(() =>
    writeFacts(
      text(form, 'resource') as FactResource,
      record(form),
      facts,
      text(form, 'note'),
    ),
  );
}

/** Retire one fact by id, whoever wrote it. */
export async function retireFactAction(form: FormData): Promise<ActionResult> {
  return attempt(() => retireFact(Number(form.get('id')), text(form, 'note')));
}

/**
 * Mark a value known to be false, so no import brings it back.
 *
 * The claim is written again as the signed-in account with rank `deprecated`, on
 * the record the fact sits on.
 */
export async function deprecateFactAction(
  form: FormData,
): Promise<ActionResult> {
  const fact = {
    value: text(form, 'value'),
    lang: text(form, 'lang') || null,
    source_url: text(form, 'source_url') || null,
    rank: 'deprecated' as const,
  };
  return attempt(() =>
    writeFacts(
      text(form, 'resource') as FactResource,
      record(form),
      { [text(form, 'property')]: [fact] },
      text(form, 'note'),
    ),
  );
}
