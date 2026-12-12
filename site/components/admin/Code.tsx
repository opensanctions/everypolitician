import styles from '@/styles/admin/Code.module.scss';

/**
 * Show an identifier: a code, key, level or email in the code font, never wrapping.
 *
 * `title` names what the code stands for, shown on hover.
 */
export default function Code({
  title,
  children,
}: React.PropsWithChildren<{ title?: string }>) {
  return (
    <span className={styles.code} title={title}>
      {children}
    </span>
  );
}
