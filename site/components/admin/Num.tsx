import { formatNumber } from '@/lib/cadre/format';
import styles from '@/styles/admin/Num.module.scss';

/** Show a count or amount with grouped thousands and figures that line up in columns. */
export default function Num({ value }: { value: number }) {
  return <span className={styles.num}>{formatNumber(value)}</span>;
}
