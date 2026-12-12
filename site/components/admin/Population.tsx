import Num from '@/components/admin/Num';
import styles from '@/styles/admin/Population.module.scss';

/**
 * Show a territory's population, or warn that it is unknown.
 *
 * Rules with a minimum population skip a territory whose population is unknown, so
 * the gap is marked rather than left blank.
 */
export default function Population({ value }: { value: number | null }) {
  if (value === null) {
    return (
      <span
        className={styles.unknown}
        title="Rules with a minimum population skip a territory whose population is unknown"
      >
        unknown
      </span>
    );
  }
  return <Num value={value} />;
}
