import styles from '@/styles/admin/Notice.module.scss';

/** Put one sentence where a page's content would be, such as why it cannot be shown. */
export default function Notice({ children }: React.PropsWithChildren) {
  return <p className={styles.notice}>{children}</p>;
}
