import 'server-only';

import { cache } from 'react';

import { cadreFetch, cadreShared, listAll } from '@/lib/cadre/client';
import type {
  Account,
  AccountCreate,
  AccountCreated,
  AccountName,
  AccountSecret,
  AccountWrite,
} from '@/lib/cadre/types';

function audit(note: string | undefined) {
  return note ? { note } : undefined;
}

/** Return the signed-in account; the layout and the page share one call per request. */
export const getMe = cache(() => cadreFetch<Account>('/me'));

/** The cache tag of the account names, for a write that adds or renames an account. */
export const ACCOUNT_NAMES_TAG = 'cadre-account-names';

/**
 * Return every account's name by id, so authors of facts and events show by name.
 *
 * Any account may read these; the rest of an account is admin's.
 */
export const listAccountNames = cache(
  async (): Promise<Record<number, string>> => {
    const names = await cadreShared<AccountName[]>('/accounts/_names', {
      tag: ACCOUNT_NAMES_TAG,
    });
    return Object.fromEntries(names.map(({ id, name }) => [id, name]));
  },
);

/** Return every account, for the Accounts screen to search and filter in the browser. */
export function listAccounts(): Promise<Account[]> {
  return listAll<Account>('/accounts');
}

export async function createJob(
  name: string,
  roles: string[],
  note?: string,
): Promise<AccountCreated> {
  const body: AccountCreate = { name, roles, audit: audit(note) };
  return cadreFetch<AccountCreated>('/accounts', { method: 'POST', body });
}

export async function writeAccount(
  id: number,
  change: Pick<AccountWrite, 'roles' | 'disabled'>,
  note?: string,
): Promise<Account> {
  const body: AccountWrite = { ...change, audit: audit(note) };
  return cadreFetch<Account>(`/accounts/${id}`, { method: 'PATCH', body });
}

export async function rotateSecret(id: number, note?: string): Promise<string> {
  const path = `/accounts/${id}/_rotate`;
  const query = { note: note || undefined };
  return (await cadreFetch<AccountSecret>(path, { method: 'POST', query }))
    .secret;
}

/** Replace the signed-in account's own secret, for scripts and running admin locally. */
export async function rotateMySecret(note?: string): Promise<string> {
  const query = { note: note || undefined };
  return (
    await cadreFetch<AccountSecret>('/me/_rotate', { method: 'POST', query })
  ).secret;
}
