import 'server-only';

import { cache } from 'react';

import { cadreFetch } from '@/lib/cadre/client';
import type {
  Account,
  AccountCreate,
  AccountCreated,
  AccountPage,
  AccountSecret,
  AccountWrite,
} from '@/lib/cadre/types';

// The most cadre lists in one page.
const LIST_LIMIT = 1000;

function audit(note: string | undefined) {
  return note ? { note } : undefined;
}

/** Return the signed-in account; the layout and the page share one call per request. */
export const getMe = cache(() => cadreFetch<Account>('/me'));

/** Return every account, for the Accounts screen to search and filter in the browser. */
export async function listAccounts(): Promise<Account[]> {
  const page = await cadreFetch<AccountPage>('/accounts', {
    query: { limit: LIST_LIMIT },
  });
  if (page.total > page.results.length) {
    throw new Error(
      `cadre holds ${page.total} accounts, more than one page lists`,
    );
  }
  return page.results;
}

export async function createJob(
  name: string,
  roles: string[],
  note?: string,
): Promise<AccountCreated> {
  const body: AccountCreate = { name, roles, audit: audit(note) };
  return cadreFetch<AccountCreated>('/accounts', { method: 'POST', body });
}

export async function updateAccount(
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
