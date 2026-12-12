import AppBar from './AppBar';
import type { Account } from '@/lib/cadre/types';
import styles from '@/styles/admin/AdminShell.module.scss';

/** Frame every admin page in the app bar and a full-width main column that scrolls on its own. */
export default function AdminShell({
  me,
  children,
}: React.PropsWithChildren<{ me: Account | null }>) {
  return (
    <div className={styles.shell}>
      <AppBar me={me} />
      <main className={styles.main}>{children}</main>
    </div>
  );
}
