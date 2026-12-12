import { Metadata } from 'next';

import AdminShell from '@/components/admin/AdminShell';
import NotSignedIn from '@/components/admin/NotSignedIn';
import FontPreload from '@/components/FontPreload';
import { getMe } from '@/lib/cadre/accounts';
import { CadreError } from '@/lib/cadre/errors';
import { listRegimes } from '@/lib/cadre/regimes';
import { canRead } from '@/lib/cadre/roles';

import '@/styles/admin/globals.scss';

export const metadata: Metadata = {
  title: {
    template: '%s – EP admin',
    default: 'EP admin',
  },
  robots: { index: false, follow: false },
  icons: {
    icon: 'https://assets.opensanctions.org/images/ep/favicon-32.png',
  },
};

export default async function AdminLayout({
  children,
}: React.PropsWithChildren) {
  let me = null;
  let refusal = null;
  try {
    me = await getMe();
  } catch (error) {
    if (!(error instanceof CadreError && error.status === 401)) throw error;
    refusal = error.detail;
  }
  const regimes = me && canRead(me) ? await listRegimes() : [];
  return (
    <html lang="en">
      <head>
        <FontPreload />
      </head>
      <body>
        <AdminShell me={me} regimes={regimes}>
          {refusal ? <NotSignedIn detail={refusal} /> : children}
        </AdminShell>
      </body>
    </html>
  );
}
