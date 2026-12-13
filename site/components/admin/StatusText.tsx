import { Badge } from 'react-bootstrap';

import type { PersonStatus, Status, TenureStatus } from '@/lib/cadre/types';

// The healthy state of each kind of status: a territory, body or position that is
// active, a person cadre processes, a tenure still held, an account that may sign in.
const HEALTHY = new Set(['active', 'current', 'enabled']);

// A person cadre stops processing shows as a pill, coloured by how far it reaches:
// lapsed follows from exposure, restricted and suppressed are an admin's decision.
// Badge's own default fill is primary, so the quiet grey pill names `light`.
const PERSON_PILLS: Partial<Record<string, { bg: string; text?: string }>> = {
  lapsed: { bg: 'light' },
  restricted: { bg: 'warning-subtle', text: 'warning' },
  suppressed: { bg: 'danger-subtle', text: 'danger' },
};

/**
 * Show a status as a word, muted in its healthy state, so only the exception stands
 * out: a lapsed person, an ended tenure, a dissolved position.
 */
export default function StatusText({
  status,
}: {
  status: Status | PersonStatus | TenureStatus | 'enabled' | 'disabled';
}) {
  const pill = PERSON_PILLS[status];
  if (pill) {
    return (
      <Badge bg={pill.bg} text={pill.text}>
        {status}
      </Badge>
    );
  }
  return (
    <span className={HEALTHY.has(status) ? 'text-body-secondary' : undefined}>
      {status}
    </span>
  );
}
