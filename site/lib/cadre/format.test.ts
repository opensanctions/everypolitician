import { describe, expect, it } from 'vitest';

import {
  formatAfterOffice,
  formatLevels,
  formatRecord,
  formatSpan,
  formatYears,
  parseRecord,
  sameTextAs,
} from '@/lib/cadre/format';
import type { Level } from '@/lib/cadre/types';

describe('format', () => {
  it.each([
    [null, 'no end'],
    [0, 'none'],
    [365, '1 year'],
    [1826, '5 years'],
    [30, '1 month'],
    [183, '6 months'],
    [400, '13 months'],
  ])('formatSpan shows %s days as %s', (days, text) => {
    expect(formatSpan(days)).toBe(text);
  });

  it.each([
    [null, 'no time limit'],
    [0, 'leaving office'],
    [365, 'leaving office + 1 year'],
  ])('formatAfterOffice shows %s days as %s', (days, text) => {
    expect(formatAfterOffice(days)).toBe(text);
  });

  it.each([
    ['2017-10-24', '2021-12-08', '2017–21'],
    ['1998', '2005-11', '1998–2005'],
    ['2025-05', null, '2025–'],
    [null, '2020', '?–2020'],
  ])('formatYears spans %s to %s as %s', (start, end, text) => {
    expect(formatYears(start, end)).toBe(text);
  });

  it.each<[Level[], string]>([
    [
      [
        'submunicipal',
        'municipal',
        'subregional',
        'regional',
        'national',
        'supranational',
        'international',
      ],
      'all levels',
    ],
    [['municipal', 'national'], 'national, municipal'],
  ])(
    'formatLevels names every level or lists them top down',
    (levels, text) => {
      expect(formatLevels(levels)).toBe(text);
    },
  );

  it('sameTextAs points a repeated quote at the first rule that has it', () => {
    const same = sameTextAs([
      { code: 'A', quote: 'ministers' },
      { code: 'B', quote: null },
      { code: 'C', quote: 'ministers' },
      { code: 'D', quote: 'judges' },
    ]);
    expect(Object.fromEntries(same)).toEqual({ C: 'A' });
  });

  it.each([
    ['ep', '12'],
    ['mysociety_ep', 'term/2021-09-26'],
  ])('parseRecord reads back what formatRecord writes', (namespace, key) => {
    expect(parseRecord(formatRecord({ namespace, key }))).toEqual({
      namespace,
      key,
    });
  });
});
