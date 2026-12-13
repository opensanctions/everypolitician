'use client';

import { useState } from 'react';
import {
  Dropdown,
  DropdownDivider,
  DropdownItem,
  DropdownMenu,
  DropdownToggle,
} from 'react-bootstrap';
import { ThreeDots } from 'react-bootstrap-icons';

import {
  rotateSecretAction,
  setDisabledAction,
  setRolesAction,
} from '@/app/(admin)/admin/accounts/actions';
import ActionDialog from '@/components/admin/ActionDialog';
import RoleFields from '@/components/admin/RoleFields';
import SecretActionDialog from '@/components/admin/SecretActionDialog';
import type { Account } from '@/lib/cadre/types';
import styles from '@/styles/admin/AccountsTable.module.scss';

/** Offer the writes on one account from its row's menu, each in its own dialog. */
export default function AccountActions({ account }: { account: Account }) {
  const [open, setOpen] = useState<'roles' | 'disable' | 'rotate' | null>(null);
  const close = () => setOpen(null);
  return (
    <>
      <Dropdown align="end">
        <DropdownToggle
          variant="link"
          size="sm"
          className={styles.menu}
          aria-label={`Actions for ${account.name}`}
        >
          <ThreeDots aria-hidden />
        </DropdownToggle>
        <DropdownMenu>
          <DropdownItem as="button" onClick={() => setOpen('roles')}>
            Edit roles…
          </DropdownItem>
          {account.kind === 'job' && (
            <DropdownItem as="button" onClick={() => setOpen('rotate')}>
              Rotate secret…
            </DropdownItem>
          )}
          <DropdownDivider />
          <DropdownItem
            as="button"
            className={account.disabled ? undefined : 'text-danger'}
            onClick={() => setOpen('disable')}
          >
            {account.disabled ? 'Enable…' : 'Disable…'}
          </DropdownItem>
        </DropdownMenu>
      </Dropdown>
      {open === 'roles' && (
        <ActionDialog
          title="Edit roles"
          subject={account.name}
          submit="Save roles"
          notePlaceholder="Why the roles change"
          hidden={{ id: String(account.id) }}
          action={setRolesAction}
          onDone={close}
          onCancel={close}
        >
          <RoleFields checked={account.roles} />
          <p className="mb-0 text-body-secondary">
            Roles take effect on the account’s next request. A change that would
            leave no enabled admin is refused.
          </p>
        </ActionDialog>
      )}
      {open === 'disable' && (
        <ActionDialog
          title={`${account.disabled ? 'Enable' : 'Disable'} ${account.name}`}
          submit={account.disabled ? 'Enable account' : 'Disable account'}
          danger={!account.disabled}
          notePlaceholder={`Why the account is ${account.disabled ? 'enabled' : 'disabled'}`}
          hidden={{
            id: String(account.id),
            disabled: String(!account.disabled),
          }}
          action={setDisabledAction}
          onDone={close}
          onCancel={close}
        >
          <p className="mb-0">
            {account.disabled
              ? 'Its secret and sign-ins are accepted again from the next request.'
              : 'Its secret and sign-ins are refused from the next request. The account stays as the author of its audit events and facts, and signing in does not bring it back.'}
          </p>
        </ActionDialog>
      )}
      {open === 'rotate' && (
        <SecretActionDialog
          title="Rotate secret"
          subject={account.name}
          submit="Rotate secret"
          notePlaceholder="Why the secret is replaced"
          hidden={{ id: String(account.id) }}
          action={rotateSecretAction}
          secretTitle="Secret rotated"
          secretSubject={account.name}
          onClose={close}
        >
          <p className="mb-0">
            The current secret stops working at once; the job needs the new one
            before its next run.
          </p>
        </SecretActionDialog>
      )}
    </>
  );
}
