import Link from 'next/link';

import styles from '@/styles/admin/Toolbar.module.scss';

/**
 * Head an admin view with its title, an optional count or id, and the view's actions.
 *
 * Use one per view, directly above the list or form it describes. A detail view
 * names the list it belongs to as `parent`, which reads as a breadcrumb.
 */
export default function Toolbar({
  title,
  parent,
  meta,
  children,
}: React.PropsWithChildren<{
  title: string;
  parent?: { href: string; label: string };
  meta?: React.ReactNode;
}>) {
  return (
    <div className={styles.toolbar}>
      {parent && (
        <>
          <Link href={parent.href} className={styles.parent}>
            {parent.label}
          </Link>
          <span className={styles.separator} aria-hidden="true">
            /
          </span>
        </>
      )}
      <h1 className={styles.title}>{title}</h1>
      {meta && <span className={styles.meta}>{meta}</span>}
      {children && <div className={styles.actions}>{children}</div>}
    </div>
  );
}
