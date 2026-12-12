import { formatStamp } from '@/lib/cadre/format';
import styles from '@/styles/admin/Stamp.module.scss';

/** Show when something happened, to the minute, as every admin table and header does. */
export default function Stamp({ at }: { at: string }) {
  return (
    <time className={styles.stamp} dateTime={at}>
      {formatStamp(at)}
    </time>
  );
}
