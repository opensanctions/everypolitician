import { ArrowRepeat } from 'react-bootstrap-icons';

import Hint from '@/components/admin/Hint';
import styles from '@/styles/admin/Picked.module.scss';

/**
 * Mark a value cadre picks from facts rather than takes from a write.
 *
 * Put it after a picked column, such as a person's birth date or a tenure's start,
 * so a reader knows to change the facts, not the value. `from` says which facts
 * and how, shown on hover and focus.
 */
export default function Picked({ from }: { from: string }) {
  return (
    <Hint text={from}>
      <span
        className={styles.picked}
        role="img"
        tabIndex={0}
        aria-label={`Computed: ${from}`}
      >
        <ArrowRepeat aria-hidden="true" />
      </span>
    </Hint>
  );
}
