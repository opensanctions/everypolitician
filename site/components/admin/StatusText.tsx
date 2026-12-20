import { Badge } from 'react-bootstrap';

import type {
  PageStatus,
  PersonStatus,
  Status,
  TenureStatus,
} from '@/lib/cadre/types';

// The healthy state of each kind of status: a territory, body or position that is
// active, a person cadre processes, a tenure still held, an account that may sign in.
const HEALTHY = new Set(['active', 'current', 'enabled']);

// Pending and removed follow tenures and life dates. Restriction and suppression
// are decisions.
const PERSON_PILLS: Partial<Record<string, { bg: string; text?: string }>> = {
  pending: { bg: 'info-subtle', text: 'info' },
  removed: { bg: 'light' },
  restricted: { bg: 'warning-subtle', text: 'warning' },
  suppressed: { bg: 'danger-subtle', text: 'danger' },
};

/**
 * Show a status as a word, muted in its healthy state, so only the exception stands
 * out: a removed person, an ended tenure, a dissolved position.
 */
export default function StatusText({
  status,
}: {
  status:
    Status | PersonStatus | TenureStatus | PageStatus | 'enabled' | 'disabled';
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
