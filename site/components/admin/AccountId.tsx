import styles from '@/styles/admin/AccountId.module.scss';

/** Refer to an account by its id, as authors and actors appear where names need admin. */
export default function AccountId({ id }: { id: number }) {
  return <span className={styles.id}>#{id}</span>;
}
