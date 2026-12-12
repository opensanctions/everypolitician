import AccountId from '@/components/admin/AccountId';
import Code from '@/components/admin/Code';
import MySecretButton from '@/components/admin/MySecretButton';
import Stamp from '@/components/admin/Stamp';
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
            {me.name} <AccountId id={me.id} />
          </dd>
        </div>
        <div>
          <dt>Email</dt>
          <dd>{me.email && <Code>{me.email}</Code>}</dd>
        </div>
        <div>
          <dt>Roles</dt>
          <dd>
            <Code>{me.roles.join(', ')}</Code>
          </dd>
        </div>
        <div>
          <dt>Created</dt>
          <dd>
            <Stamp at={me.created_at} />
          </dd>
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
