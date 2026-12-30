import { describe, expect, it } from 'vitest';

import { formatHeld } from '@/lib/cadre/exposure';
import type { PersonExposure } from '@/lib/cadre/types';

function person(
  pending: PersonExposure['pending'],
  remove_on: string | null,
): PersonExposure {
  return {
    person: 88,
    as_of: '2026-12-13',
    discarded: null,
    regimes: [],
    in_scope: pending !== 'out_of_scope',
    pending,
    remove_on,
    tenures: [],
  };
}

describe('exposure', () => {
  it.each([
    ['a person in scope', person(null, null), 'with no end: in scope'],
    ['a dead person', person('dead', '2030-01-01'), 'until 2030-01-01: died'],
    [
      'a person out of scope',
      person('out_of_scope', '2027-02-01'),
      'until 2027-02-01: out of scope',
    ],
    [
      'a day that has come',
      person('out_of_scope', '2026-12-13'),
      'until 2026-12-13, passed: out of scope',
    ],
  ])('formatHeld says how long data is held for %s', (_, exposure, text) => {
    expect(formatHeld(exposure)).toEqual(text);
  });
});
