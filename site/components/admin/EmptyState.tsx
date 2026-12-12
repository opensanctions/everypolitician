import styles from '@/styles/admin/EmptyState.module.scss';

/** Say that a list or tab has nothing to show, with an optional line on why or what to try. */
export default function EmptyState({
  title,
  children,
}: React.PropsWithChildren<{ title: string }>) {
  return (
    <div className={styles.empty}>
      <strong>{title}</strong>
      {children && <span>{children}</span>}
    </div>
  );
}
