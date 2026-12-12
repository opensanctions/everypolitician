import { Metadata } from 'next';

import AccountsTable, {
  type AccountsView,
} from '@/components/admin/AccountsTable';
import NewJobButton from '@/components/admin/NewJobButton';
import SignedInPanel from '@/components/admin/SignedInPanel';
import Toolbar from '@/components/admin/Toolbar';
import { getMe, listAccounts } from '@/lib/cadre/accounts';
import { ADMIN } from '@/lib/cadre/roles';
import styles from '@/styles/admin/AccountsPage.module.scss';

export const metadata: Metadata = { title: 'Accounts' };

type Props = {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

function parseView(params: Awaited<Props['searchParams']>): AccountsView {
  const { q, kind, disabled } = params;
  return {
    q: typeof q === 'string' && q.trim() ? q.trim() : undefined,
    kind: kind === 'user' || kind === 'job' ? kind : 'all',
    disabled: disabled === '1',
  };
}

export default async function AccountsPage({ searchParams }: Props) {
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
        <AccountsTable
          accounts={accounts}
          view={parseView(await searchParams)}
        />
      </div>
    </>
  );
}
