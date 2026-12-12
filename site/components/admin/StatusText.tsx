import type { Status } from '@/lib/cadre/types';
import styles from '@/styles/admin/StatusText.module.scss';

/** Show a resource's status as a word, muted while active, so only the exception stands out. */
export default function StatusText({ status }: { status: Status }) {
  return (
    <span className={status === 'active' ? styles.active : undefined}>
      {status}
    </span>
  );
}
