'use client';

import Link from 'next/link';
import { useCallback, useState } from 'react';
import {
  ButtonGroup,
  Dropdown,
  DropdownDivider,
  DropdownItem,
  DropdownMenu,
  DropdownToggle,
  FormControl,
} from 'react-bootstrap';
import { ThreeDots } from 'react-bootstrap-icons';

import {
  rotateSecretAction,
  setRolesAction,
  setDisabledAction,
} from '@/app/(admin)/admin/accounts/actions';
import AccountId from '@/components/admin/AccountId';
import ActionDialog from '@/components/admin/ActionDialog';
import Code from '@/components/admin/Code';
import DataTable from '@/components/admin/DataTable';
import Frame from '@/components/admin/Frame';
import RoleFields from '@/components/admin/RoleFields';
import SecretDialog from '@/components/admin/SecretDialog';
import Stamp from '@/components/admin/Stamp';
import useUrlQuery from '@/components/admin/useUrlQuery';
import { viewHref } from '@/lib/admin/view';
import type { Account, AccountKind } from '@/lib/cadre/types';
import styles from '@/styles/admin/AccountsTable.module.scss';

type Kind = AccountKind | 'all';

/** The search and filters the Accounts screen shows, as its URL carries them. */
export type AccountsView = { q?: string; kind: Kind; disabled: boolean };
type Dialog = {
  type: 'roles' | 'disable' | 'rotate' | 'secret';
  account: Account;
};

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
 * browser over what cadre returned. Each row's menu opens the dialog for one write.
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
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [secret, setSecret] = useState('');

  const close = useCallback(() => {
    setDialog(null);
    setSecret('');
  }, []);
  const rotated = useCallback((result: { secret?: string }) => {
    setSecret(result.secret ?? '');
    setDialog((d) => d && { ...d, type: 'secret' });
  }, []);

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
    <div className={styles.list}>
      <div className={styles.filters}>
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
        <span className={styles.summary}>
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
                  <AccountId id={a.id} />
                </td>
                <td className={styles.muted}>{a.kind}</td>
                <td>{a.email && <Code>{a.email}</Code>}</td>
                <td>
                  <Code>{a.roles.join(', ')}</Code>
                </td>
                <td className={styles.muted}>
                  {a.kind === 'user' ? 'Google IAP' : 'secret'}
                </td>
                <td>
                  <Stamp at={a.created_at} />
                </td>
                <td>
                  <Stamp at={a.updated_at} />
                </td>
                <td className={a.disabled ? undefined : styles.muted}>
                  {a.disabled ? 'disabled' : 'enabled'}
                </td>
                <td className={styles.actions}>
                  <Dropdown align="end">
                    <DropdownToggle
                      variant="link"
                      size="sm"
                      className={styles.menu}
                      aria-label={`Actions for ${a.name}`}
                    >
                      <ThreeDots aria-hidden />
                    </DropdownToggle>
                    <DropdownMenu>
                      <DropdownItem
                        as="button"
                        onClick={() => setDialog({ type: 'roles', account: a })}
                      >
                        Edit roles…
                      </DropdownItem>
                      {a.kind === 'job' && (
                        <DropdownItem
                          as="button"
                          onClick={() =>
                            setDialog({ type: 'rotate', account: a })
                          }
                        >
                          Rotate secret…
                        </DropdownItem>
                      )}
                      <DropdownDivider />
                      <DropdownItem
                        as="button"
                        className={a.disabled ? undefined : 'text-danger'}
                        onClick={() =>
                          setDialog({ type: 'disable', account: a })
                        }
                      >
                        {a.disabled ? 'Enable…' : 'Disable…'}
                      </DropdownItem>
                    </DropdownMenu>
                  </Dropdown>
                </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        <div className={styles.foot}>
          Accounts are disabled, never deleted: they author the audit log.
        </div>
      </Frame>

      {dialog?.type === 'roles' && (
        <ActionDialog
          title="Edit roles"
          subject={dialog.account.name}
          submit="Save roles"
          notePlaceholder="Why the roles change"
          hidden={{ id: String(dialog.account.id) }}
          action={setRolesAction}
          onDone={close}
          onCancel={close}
        >
          <RoleFields checked={dialog.account.roles} />
          <p className="mb-0 text-muted">
            Roles take effect on the account’s next request. A change that would
            leave no enabled admin is refused.
          </p>
        </ActionDialog>
      )}
      {dialog?.type === 'disable' && (
        <ActionDialog
          title={`${dialog.account.disabled ? 'Enable' : 'Disable'} ${dialog.account.name}`}
          submit={
            dialog.account.disabled ? 'Enable account' : 'Disable account'
          }
          danger={!dialog.account.disabled}
          notePlaceholder={`Why the account is ${dialog.account.disabled ? 'enabled' : 'disabled'}`}
          hidden={{
            id: String(dialog.account.id),
            disabled: String(!dialog.account.disabled),
          }}
          action={setDisabledAction}
          onDone={close}
          onCancel={close}
        >
          <p className="mb-0">
            {dialog.account.disabled
              ? 'Its secret and sign-ins are accepted again from the next request.'
              : 'Its secret and sign-ins are refused from the next request. The account stays as the author of its audit events and facts, and signing in does not bring it back.'}
          </p>
        </ActionDialog>
      )}
      {dialog?.type === 'rotate' && (
        <ActionDialog
          title="Rotate secret"
          subject={dialog.account.name}
          submit="Rotate secret"
          notePlaceholder="Why the secret is replaced"
          hidden={{ id: String(dialog.account.id) }}
          action={rotateSecretAction}
          onDone={rotated}
          onCancel={close}
        >
          <p className="mb-0">
            The current secret stops working at once; the job needs the new one
            before its next run.
          </p>
        </ActionDialog>
      )}
      {dialog?.type === 'secret' && (
        <SecretDialog
          title="Secret rotated"
          subject={dialog.account.name}
          secret={secret}
          onClose={close}
        />
      )}
    </div>
  );
}
