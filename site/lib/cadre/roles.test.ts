import { describe, expect, it } from 'vitest';

import { canEditData, canRead } from '@/lib/cadre/roles';

describe('roles', () => {
  it.each([
    [['admin'], true, true],
    [['data-viewer'], true, false],
    [['data-editor'], false, true],
    [['data-viewer', 'data-editor'], true, true],
    [['policy-editor'], false, false],
    [[], false, false],
  ])('%j reads %s and edits data %s', (roles, reads, edits) => {
    expect(canRead({ roles })).toBe(reads);
    expect(canEditData({ roles })).toBe(edits);
  });
});
