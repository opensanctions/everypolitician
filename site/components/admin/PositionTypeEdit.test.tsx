import { describe, expect, it, vi } from 'vitest';

import { matchTypes } from '@/components/admin/PositionTypeEdit';

vi.mock('@/app/(admin)/admin/positions/[id]/actions', () => ({
  setPositionTypeAction: vi.fn(),
}));

const TYPES = [
  { code: 'legislature.member', label: 'Member of a legislature' },
  { code: 'government.minister', label: 'Minister' },
  { code: 'government.head', label: 'Head of government' },
];

describe('matchTypes', () => {
  it.each([
    ['', TYPES.map((t) => t.code)],
    ['MINISTER', ['government.minister']],
    ['legislature', ['legislature.member']],
    ['gov head', ['government.head']],
    ['nothing', []],
  ])('matches %j on code and label', (query, codes) => {
    expect(matchTypes(TYPES, query).map((t) => t.code)).toEqual(codes);
  });
});
