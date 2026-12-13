import { describe, expect, it } from 'vitest';

import { markOf } from '@/components/admin/Compare';

describe('markOf', () => {
  it.each([
    [['1955-11-11'], ['1955-11-11'], 'same'],
    [['Merz', 'Friedrich Merz'], ['Friedrich Merz', 'Merz'], 'same'],
    [['1955-11-11'], ['1955'], 'conflict'],
    [['Merz', 'Fritz Merz'], ['Friedrich Merz'], undefined],
    [['1955-11-11'], [], undefined],
    [[], [], undefined],
  ])('marks %j against %j as %s', (kept, gone, mark) => {
    expect(markOf(kept, gone)).toBe(mark);
  });
});
