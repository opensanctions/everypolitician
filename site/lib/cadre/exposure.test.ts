import { describe, expect, it } from 'vitest';

import { formatKept } from '@/lib/cadre/exposure';
import type { PersonExposure, TenureExposure } from '@/lib/cadre/types';

function tenure(
  until: string | null,
  rule = 'EU-1',
  days = 1826,
): TenureExposure {
  return {
    tenure: 1,
    as_of: '2026-12-13',
    position: {
      position: 1,
      status: 'active',
      rules: [rule],
      regimes: ['EU-AMLR'],
      topics: [],
      retention: { rule, days },
    },
    status: until === null ? 'current' : 'ended',
    ended_on: null,
    windows: [],
    retention: { rule, until },
  };
}

function person(
  tenures: TenureExposure[],
  retained: boolean,
  retained_until: string | null,
): PersonExposure {
  return {
    person: 88,
    as_of: '2026-12-13',
    discarded: null,
    regimes: [],
    retained,
    retained_until,
    tenures,
  };
}

describe('exposure', () => {
  it.each([
    [
      'a tenure still held',
      person([tenure('2020-12-31'), tenure(null, 'EU-2')], true, null),
      { kept: 'while a tenure is held, then 5 years', rule: 'EU-2' },
    ],
    [
      'the latest retention',
      person([tenure('2031-05-06')], true, '2031-05-06'),
      { kept: 'until 2031-05-06', rule: 'EU-1' },
    ],
    [
      'a retention that has run out',
      person([tenure('2020-12-31')], false, '2020-12-31'),
      { kept: 'until 2020-12-31, passed', rule: 'EU-1' },
    ],
    [
      'a retention the system rules cut short',
      person([tenure(null)], true, '2030-01-01'),
      { kept: 'until 2030-01-01, by the system rules' },
    ],
    [
      'no rule naming a period',
      person([], false, null),
      { kept: 'not kept: no rule names a period' },
    ],
  ])('formatKept says how long data is kept for %s', (_, exposure, text) => {
    expect(formatKept(exposure)).toEqual(text);
  });
});
