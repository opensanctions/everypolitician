import AccountId from '@/components/admin/AccountId';
import EmptyState from '@/components/admin/EmptyState';
import Stamp from '@/components/admin/Stamp';
import type { EventRead } from '@/lib/cadre/types';
import styles from '@/styles/admin/HistoryLog.module.scss';

/**
 * List the write calls that touched a resource, newest first, from its audit log.
 *
 * Each event shows when, by which account, on which route and with what note; the
 * request body it sent folds out under "Show request".
 */
export default function HistoryLog({ events }: { events: EventRead[] }) {
  if (events.length === 0) return <EmptyState title="No history." />;
  return (
    <ul className={styles.log}>
      {events.map((event) => (
        <li key={event.id} className={styles.event}>
          <span className={styles.time}>
            <Stamp at={event.created_at} />
          </span>
          <div className={styles.what}>
            <span>
              <AccountId id={event.account_id} />{' '}
              <span className={styles.action}>{event.action}</span>
            </span>
            {event.note && <span className={styles.note}>{event.note}</span>}
            {event.body !== null && (
              <details>
                <summary className={styles.summary}>Show request</summary>
                <pre className={styles.body}>
                  {JSON.stringify(event.body, null, 2)}
                </pre>
              </details>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}
