import AccountName from '@/components/admin/AccountName';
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
export default function HistoryLog({
  events,
  accounts,
}: {
  events: EventRead[];
  /** Account names by id, from `listAccountNames`. */
  accounts: Record<number, string>;
}) {
  if (events.length === 0) return <EmptyState title="No history." />;
  return (
    <ul className={styles.log}>
      {events.map((event) => (
        <li key={event.id} className={styles.event}>
          <span className="flex-shrink-0">
            <Stamp at={event.created_at} />
          </span>
          <div className={styles.what}>
            <span>
              <AccountName
                id={event.account_id}
                name={accounts[event.account_id]}
              />{' '}
              <span className="font-monospace text-body-secondary">
                {event.action}
              </span>
            </span>
            {event.note && (
              <span className="text-body-secondary">{event.note}</span>
            )}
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
