import { ExposureMark, STATE_MEANING } from '@/components/admin/ExposureState';
import type { WindowState } from '@/lib/cadre/types';

/** Say what the exposure states a table shows mean, each beside its square. */
export default function ExposureLegend({ states }: { states: WindowState[] }) {
  return (
    <span className="d-flex flex-wrap column-gap-3 small text-body-secondary">
      {states.map((state) => (
        <span key={state} className="text-nowrap">
          <ExposureMark state={state} />
          {state}: {STATE_MEANING[state]}
        </span>
      ))}
    </span>
  );
}
