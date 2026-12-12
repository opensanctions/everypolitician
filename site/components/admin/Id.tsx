import styles from '@/styles/admin/Id.module.scss';

/** Refer to a resource or account by its id, as `#12`, where no name can be shown. */
export default function Id({ id }: { id: number }) {
  return <span className={styles.id}>#{id}</span>;
}
