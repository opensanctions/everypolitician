import MySecretButton from '@/components/admin/MySecretButton';
import { formatStamp } from '@/lib/cadre/format';
import type { Account } from '@/lib/cadre/types';
import styles from '@/styles/admin/SignedInPanel.module.scss';

/** Show the signed-in account as cadre sees it at `/me`, with a way to make a personal secret. */
export default function SignedInPanel({ me }: { me: Account }) {
  return (
    <section className={styles.panel} aria-labelledby="signed-in-title">
      <h2 id="signed-in-title" className={styles.header}>
        Signed in as
      </h2>
      <dl className={styles.fields}>
        <div>
          <dt>Name</dt>
          <dd>
            {me.name} <span className={styles.id}>#{me.id}</span>
          </dd>
        </div>
        <div>
          <dt>Email</dt>
          <dd className={styles.mono}>{me.email}</dd>
        </div>
        <div>
          <dt>Roles</dt>
          <dd className={styles.mono}>{me.roles.join(', ')}</dd>
        </div>
        <div>
          <dt>Created</dt>
          <dd className={styles.mono}>{formatStamp(me.created_at)}</dd>
        </div>
        <div>
          <dt>Personal secret</dt>
          <dd>
            <MySecretButton name={me.name} />
          </dd>
        </div>
      </dl>
    </section>
  );
}
