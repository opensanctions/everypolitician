import { describe, expect, it } from 'vitest';

import {
  formatCount,
  formatLevels,
  formatRecord,
  formatSpan,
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
    [1, '1 fact'],
    [3, '3 facts'],
    [1200, '1,200 facts'],
  ])('formatCount counts %s as %s', (n, text) => {
    expect(formatCount(n, 'fact')).toBe(text);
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
