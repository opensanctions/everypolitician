'use client';

import Link from 'next/link';
import { ButtonGroup, FormControl } from 'react-bootstrap';

import AccountActions from '@/components/admin/AccountActions';
import Id from '@/components/admin/Id';
import Code from '@/components/admin/Code';
import DataTable from '@/components/admin/DataTable';
import Frame from '@/components/admin/Frame';
import Missing from '@/components/admin/Missing';
import Stamp from '@/components/admin/Stamp';
import StatusText from '@/components/admin/StatusText';
import useUrlQuery from '@/components/admin/useUrlQuery';
import { viewHref } from '@/lib/admin/view';
import type { Account, AccountKind } from '@/lib/cadre/types';
import styles from '@/styles/admin/AccountsTable.module.scss';

type Kind = AccountKind | 'all';

/** The search and filters the Accounts screen shows, as its URL carries them. */
export type AccountsView = { q?: string; kind: Kind; disabled: boolean };

const KINDS: [Kind, string][] = [
  ['all', 'All'],
  ['user', 'Users'],
  ['job', 'Jobs'],
];

function accountsHref(view: AccountsView): string {
  return viewHref('/admin/accounts', {
    q: view.q,
    kind: view.kind === 'all' ? undefined : view.kind,
    disabled: view.disabled ? '1' : undefined,
  });
}

function matches(account: Account, query: string): boolean {
  const text = `${account.name} ${account.email ?? ''}`.toLowerCase();
  return text.includes(query.trim().toLowerCase());
}

/**
 * List every account for admin to search, filter and manage.
 *
 * The search and filters live in the URL; the list is small, so they run in the
 * browser over what cadre returned, and the rows follow the search as it is typed.
 * Each row's menu holds the writes on that account.
 */
export default function AccountsTable({
  accounts,
  view,
}: {
  accounts: Account[];
  view: AccountsView;
}) {
  const [query, search] = useUrlQuery(view.q, (q) =>
    accountsHref({ ...view, q }),
  );

  const go = (next: Partial<AccountsView>) =>
    accountsHref({ ...view, q: query.trim() || undefined, ...next });
  const shown = accounts.filter((a) => view.disabled || !a.disabled);
  const count = (k: Kind) =>
    shown.filter((a) => k === 'all' || a.kind === k).length;
  const rows = shown.filter(
    (a) => (view.kind === 'all' || a.kind === view.kind) && matches(a, query),
  );
  const users = count('user');
  const jobs = count('job');
  const disabled = accounts.filter((a) => a.disabled).length;

  return (
    <div className="d-flex flex-column gap-2">
      <div className="d-flex flex-wrap align-items-center gap-2">
        <FormControl
          size="sm"
          type="search"
          className={styles.search}
          aria-label="Search accounts"
          placeholder="Search names and emails"
          value={query}
          onChange={(e) => search(e.target.value)}
        />
        <ButtonGroup size="sm" aria-label="Kind">
          {KINDS.map(([k, label]) => (
            <Link
              key={k}
              href={go({ kind: k })}
              className={`btn btn-outline-secondary${view.kind === k ? ' active' : ''}`}
              aria-current={view.kind === k ? 'page' : undefined}
            >
              {label} <span className={styles.count}>{count(k)}</span>
            </Link>
          ))}
        </ButtonGroup>
        <Link
          href={go({ disabled: !view.disabled })}
          className={`btn btn-sm btn-outline-secondary${view.disabled ? ' active' : ''}`}
          aria-current={view.disabled ? 'page' : undefined}
        >
          Show disabled
        </Link>
        <span className="ms-auto text-body-secondary">
          {users} users · {jobs} jobs · {disabled} disabled
        </span>
      </div>
      <Frame>
        <DataTable>
          <thead>
            <tr>
              <th>Name</th>
              <th>Kind</th>
              <th>Email</th>
              <th>Roles</th>
              <th>Signs in with</th>
              <th>Created</th>
              <th>Updated</th>
              <th>Status</th>
              <th>
                <span className="visually-hidden">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((a) => (
              <tr key={a.id} className={a.disabled ? styles.off : undefined}>
                <td>
                  {a.kind === 'job' ? <Code>{a.name}</Code> : a.name}{' '}
                  <Id id={a.id} />
                </td>
                <td className="text-body-secondary">{a.kind}</td>
                <td>
                  {a.email ? <Code>{a.email}</Code> : <Missing>none</Missing>}
                </td>
                <td>
                  <Code>{a.roles.join(', ')}</Code>
                </td>
                <td className="text-body-secondary">
                  {a.kind === 'user' ? 'Google IAP' : 'secret'}
                </td>
                <td>
                  <Stamp at={a.created_at} />
                </td>
                <td>
                  <Stamp at={a.updated_at} />
                </td>
                <td>
                  <StatusText status={a.disabled ? 'disabled' : 'enabled'} />
                </td>
                <td className={styles.actions}>
                  <AccountActions account={a} />
                </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        <div className={styles.foot}>
          Accounts are disabled, never deleted: they author the audit log.
        </div>
      </Frame>
    </div>
  );
}
