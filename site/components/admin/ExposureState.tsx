import Hint from '@/components/admin/Hint';
import type { WindowState } from '@/lib/cadre/types';
import styles from '@/styles/admin/Exposure.module.scss';

/** What each state means, as the legend and the hints say it. */
export const STATE_MEANING: Record<WindowState, string> = {
  exposed: 'the regime requires PEP treatment',
  retained: 'no longer required, still permitted',
  lapsed: 'no longer covered',
};

const WORD: Record<WindowState, string> = {
  exposed: 'text-info fw-semibold',
  retained: 'text-info',
  lapsed: 'text-body-tertiary',
};

const MARK: Record<WindowState, string> = {
  exposed: styles.mark,
  retained: `${styles.mark} ${styles.retained}`,
  lapsed: `${styles.mark} ${styles.lapsed}`,
};

/** Mark an exposure state with its square, for the legend beside a table that uses it. */
export function ExposureMark({ state }: { state: WindowState }) {
  return <span className={MARK[state]} aria-hidden="true" />;
}

/**
 * Show what one regime says about a tenure or a position: exposed, retained or
 * lapsed, as its word beside its square, with the meaning on hover.
 */
export default function ExposureState({ state }: { state: WindowState }) {
  return (
    <Hint text={`${state}: ${STATE_MEANING[state]}`}>
      <span className="text-nowrap">
        <ExposureMark state={state} />
        <span className={WORD[state]}>{state}</span>
      </span>
    </Hint>
  );
}
