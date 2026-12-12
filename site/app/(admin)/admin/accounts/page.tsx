import { Metadata } from 'next';

import AccountsTable from '@/components/admin/AccountsTable';
import NewJobButton from '@/components/admin/NewJobButton';
import SignedInPanel from '@/components/admin/SignedInPanel';
import Toolbar from '@/components/admin/Toolbar';
import { getMe, listAccounts } from '@/lib/cadre/accounts';
import { ADMIN } from '@/lib/cadre/roles';
import styles from '@/styles/admin/AccountsPage.module.scss';

export const metadata: Metadata = { title: 'Accounts' };

export default async function AccountsPage() {
  const me = await getMe();
  if (!me.roles.includes(ADMIN)) {
    return (
      <>
        <Toolbar title="Accounts" />
        <div className={styles.page}>
          <SignedInPanel me={me} />
          <p className="mb-0 text-muted">Only admin manages accounts.</p>
        </div>
      </>
    );
  }
  const accounts = await listAccounts();
  return (
    <>
      <Toolbar title="Accounts" meta={String(accounts.length)}>
        <NewJobButton />
      </Toolbar>
      <div className={styles.page}>
        <SignedInPanel me={me} />
        <AccountsTable accounts={accounts} />
      </div>
    </>
  );
}
