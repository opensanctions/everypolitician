import type { PersonStatus, Status, TenureStatus } from '@/lib/cadre/types';
import styles from '@/styles/admin/StatusText.module.scss';

// The healthy state of each kind of status: a territory, body or position that is
// active, a person cadre processes, a tenure still held, an account that may sign in.
const HEALTHY = new Set(['active', 'current', 'enabled']);

/**
 * Show a status as a word, muted in its healthy state, so only the exception stands
 * out: a lapsed person, an ended tenure, a dissolved position.
 */
export default function StatusText({
  status,
}: {
  status: Status | PersonStatus | TenureStatus | 'enabled' | 'disabled';
}) {
  return (
    <span className={HEALTHY.has(status) ? styles.healthy : undefined}>
      {status}
    </span>
  );
}
