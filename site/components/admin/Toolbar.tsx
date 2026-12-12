import styles from '@/styles/admin/Toolbar.module.scss';

/**
 * Head an admin view with its title, an optional count, and the view's actions.
 *
 * Use one per view, directly above the list or form it describes.
 */
export default function Toolbar({
  title,
  meta,
  children,
}: React.PropsWithChildren<{ title: string; meta?: string }>) {
  return (
    <div className={styles.toolbar}>
      <h1 className={styles.title}>{title}</h1>
      {meta && <span className={styles.meta}>{meta}</span>}
      {children && <div className={styles.actions}>{children}</div>}
    </div>
  );
}
