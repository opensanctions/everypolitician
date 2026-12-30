import { describe, expect, it, vi } from 'vitest';

import { createTenureAction } from '@/app/(admin)/admin/tenures/actions';

const fetched = vi.hoisted(() => vi.fn());
vi.mock('@/lib/cadre/client', () => ({ cadreFetch: fetched }));
vi.mock('next/cache', () => ({ refresh: vi.fn() }));

function form(entries: [string, string][]): FormData {
  const data = new FormData();
  for (const [key, value] of entries) data.append(key, value);
  return data;
}

describe('tenure actions', () => {
  it('create a tenure of the picked person without a key, and open it on the holders', async () => {
    fetched.mockReset().mockResolvedValue({ id: 40 });
    const result = await createTenureAction(
      form([
        ['id', '7'],
        ['value', '21'],
        ['note', 'On the official page'],
      ]),
    );
    expect(fetched).toHaveBeenCalledWith('/tenures', {
      method: 'POST',
      body: {
        person: { namespace: 'ep', key: '21' },
        position: { namespace: 'ep', key: '7' },
        audit: { note: 'On the official page' },
      },
    });
    expect(result).toEqual({
      ok: true,
      href: '/admin/positions/7/holders/?tenure=40',
    });
  });
});
