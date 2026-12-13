import { describe, expect, it, vi } from 'vitest';

import { createPositionAction } from '@/app/(admin)/admin/positions/actions';

const fetched = vi.hoisted(() => vi.fn());
vi.mock('@/lib/cadre/client', () => ({ cadreFetch: fetched }));
vi.mock('next/cache', () => ({ refresh: vi.fn() }));

function form(entries: [string, string][]): FormData {
  const data = new FormData();
  for (const [key, value] of entries) data.append(key, value);
  return data;
}

describe('position actions', () => {
  it('create a position without a key, named and in its territory, and point at its page', async () => {
    fetched.mockReset().mockResolvedValue({ id: 12 });
    const result = await createPositionAction(
      form([
        ['name', ' Minister of Finance '],
        ['territory', '3'],
        ['note', 'From the gazette'],
      ]),
    );
    expect(fetched).toHaveBeenCalledWith('/positions', {
      method: 'POST',
      body: {
        facts: { name: [{ value: 'Minister of Finance' }] },
        territory: { namespace: 'ep', key: '3' },
        audit: { note: 'From the gazette' },
      },
    });
    expect(result).toEqual({ ok: true, href: '/admin/positions/12/' });
  });
});
