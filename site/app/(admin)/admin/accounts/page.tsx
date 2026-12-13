import { Metadata } from 'next';

import AccountsTable, {
  type AccountsView,
} from '@/components/admin/AccountsTable';
import NewJobButton from '@/components/admin/NewJobButton';
import SignedInPanel from '@/components/admin/SignedInPanel';
import Toolbar from '@/components/admin/Toolbar';
import { among, text } from '@/lib/admin/view';
import { getMe, listAccounts } from '@/lib/cadre/accounts';
import { ADMIN } from '@/lib/cadre/roles';

export const metadata: Metadata = { title: 'Accounts' };

type Props = {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

function parseAccountsView(
  params: Awaited<Props['searchParams']>,
): AccountsView {
  return {
    q: text(params.q),
    kind: among(params.kind, ['user', 'job'] as const)[0] ?? 'all',
    disabled: text(params.disabled) === '1',
  };
}

export default async function AccountsPage({ searchParams }: Props) {
  const me = await getMe();
  if (!me.roles.includes(ADMIN)) {
    return (
      <>
        <Toolbar title="Accounts" />
        <div className="d-flex flex-column gap-5 p-4">
          <SignedInPanel me={me} />
          <p className="mb-0 text-body-secondary">
            Only admin manages accounts.
          </p>
        </div>
      </>
    );
  }
  const accounts = await listAccounts();
  const view = parseAccountsView(await searchParams);
  return (
    <>
      <Toolbar title="Accounts" meta={String(accounts.length)}>
        <NewJobButton />
      </Toolbar>
      <div className="d-flex flex-column gap-5 p-4">
        <SignedInPanel me={me} />
        <AccountsTable key={view.q} accounts={accounts} view={view} />
      </div>
    </>
  );
}
