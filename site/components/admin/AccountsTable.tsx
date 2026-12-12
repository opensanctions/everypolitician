'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useCallback, useState, useTransition } from 'react';
import {
  ButtonGroup,
  Dropdown,
  DropdownDivider,
  DropdownItem,
  DropdownMenu,
  DropdownToggle,
  FormControl,
  Table,
} from 'react-bootstrap';
import { ThreeDots } from 'react-bootstrap-icons';

import {
  rotateAction,
  saveRolesAction,
  setDisabledAction,
} from '@/app/(admin)/admin/accounts/actions';
import ActionDialog from '@/components/admin/ActionDialog';
import RoleFields from '@/components/admin/RoleFields';
import SecretDialog from '@/components/admin/SecretDialog';
import { formatStamp } from '@/lib/cadre/format';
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
  const query = new URLSearchParams();
  if (view.q) query.set('q', view.q);
  if (view.kind !== 'all') query.set('kind', view.kind);
  if (view.disabled) query.set('disabled', '1');
  const qs = query.toString();
  return qs ? `/admin/accounts?${qs}` : '/admin/accounts';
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
  const router = useRouter();
  const [query, setQuery] = useState(view.q ?? '');
  const [searching, startTransition] = useTransition();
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

  // Adopt the URL only when it changed from outside the box (back button); while our
  // own navigation is in flight, an older query can land and must not overwrite newer typing.
  const [seenQ, setSeenQ] = useState(view.q);
  if (seenQ !== view.q && !searching) {
    setSeenQ(view.q);
    if ((view.q ?? '') !== query.trim()) setQuery(view.q ?? '');
  }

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
          onChange={(e) => {
            const next = e.target.value;
            setQuery(next);
            if (next.trim() === query.trim()) return;
            startTransition(() =>
              router.replace(go({ q: next.trim() || undefined }), {
                scroll: false,
              }),
            );
          }}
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
      <div className={styles.frame}>
        <Table size="sm" hover className={styles.table}>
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
                  <span className={a.kind === 'job' ? styles.mono : undefined}>
                    {a.name}
                  </span>{' '}
                  <span className={styles.id}>#{a.id}</span>
                </td>
                <td className={styles.muted}>{a.kind}</td>
                <td className={styles.mono}>{a.email}</td>
                <td className={styles.mono}>{a.roles.join(', ')}</td>
                <td className={styles.muted}>
                  {a.kind === 'user' ? 'Google IAP' : 'secret'}
                </td>
                <td className={styles.stamp}>{formatStamp(a.created_at)}</td>
                <td className={styles.stamp}>{formatStamp(a.updated_at)}</td>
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
        </Table>
        <div className={styles.foot}>
          Accounts are disabled, never deleted: they author the audit log.
        </div>
      </div>

      {dialog?.type === 'roles' && (
        <ActionDialog
          title="Edit roles"
          subject={dialog.account.name}
          submit="Save roles"
          notePlaceholder="Why the roles change"
          hidden={{ id: String(dialog.account.id) }}
          action={saveRolesAction}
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
          action={rotateAction}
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
