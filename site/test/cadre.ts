/**
 * Test fixtures - cadre's account responses for behaviour tests.
 * These mock data at the system boundary (fetch, server actions).
 */
import type { Account } from '@/lib/cadre/types';

const T = '2026-12-07T10:00:00Z';

function account(
  id: number,
  kind: Account['kind'],
  name: string,
  roles: string[],
  extra: Partial<Account> = {},
): Account {
  return {
    id,
    kind,
    name,
    email: kind === 'user' ? `${name}@example.org` : null,
    roles,
    disabled: false,
    created_at: T,
    updated_at: T,
    ...extra,
  };
}

export const me = account(1, 'user', 'ada', ['admin']);

export const accounts: Account[] = [
  me,
  account(2, 'user', 'bob', ['data-viewer']),
  account(3, 'job', 'wd-persons', ['data-viewer', 'data-editor']),
  account(4, 'job', 'regime-data', ['data-viewer', 'policy-editor']),
  account(5, 'job', 'abgeordnetenwatch', ['data-viewer'], { disabled: true }),
];
