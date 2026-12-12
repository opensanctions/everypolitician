import styles from '@/styles/admin/PositionTypeName.module.scss';

/** Name a position's type by its code, with its label on hover, or say it has none. */
export default function PositionTypeName({
  code,
  label,
}: {
  code: string | null;
  label?: string;
}) {
  if (code === null) return <span className={styles.none}>not aligned</span>;
  return (
    <span className={styles.code} title={label}>
      {code}
    </span>
  );
}
