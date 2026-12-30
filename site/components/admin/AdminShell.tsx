import AppBar from './AppBar';
import type { Account, Regime } from '@/lib/cadre/types';
import styles from '@/styles/admin/AdminShell.module.scss';

/** Frame every admin page in the app bar and a full-width main column that scrolls on its own. */
export default function AdminShell({
  me,
  regimes,
  children,
}: React.PropsWithChildren<{ me: Account | null; regimes: Regime[] }>) {
  return (
    <div className={styles.shell}>
      <AppBar me={me} regimes={regimes} />
      <main className={styles.main}>{children}</main>
    </div>
  );
}
