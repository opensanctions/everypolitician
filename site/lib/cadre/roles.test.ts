import { describe, expect, it } from 'vitest';

import { canEditData, canEditPolicy, canRead } from '@/lib/cadre/roles';

describe('roles', () => {
  it.each([
    [['admin'], true, true, true],
    [['data-viewer'], true, false, false],
    [['data-editor'], true, true, false],
    [['data-viewer', 'data-editor'], true, true, false],
    [['policy-editor'], true, false, true],
    [['overlord'], false, false, false],
    [[], false, false, false],
  ])(
    '%j reads %s, edits data %s and policy %s',
    (roles, reads, data, policy) => {
      expect(canRead({ roles })).toBe(reads);
      expect(canEditData({ roles })).toBe(data);
      expect(canEditPolicy({ roles })).toBe(policy);
    },
  );
});
