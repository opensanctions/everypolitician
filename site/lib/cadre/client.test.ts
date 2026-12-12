import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { cadreFetch } from '@/lib/cadre/client';
import { CadreError } from '@/lib/cadre/errors';
import { jsonResponse } from '@/test/opensanctions';
import { addFetchHandler, mockFetch } from '@/vitest.setup';

vi.mock('next/headers', () => ({ headers: async () => new Headers() }));

describe('cadreFetch', () => {
  beforeEach(() => {
    vi.stubEnv('NODE_ENV', 'development');
    vi.stubEnv('CADRE_DEV_SECRET', 'cadre_dev');
    vi.stubEnv('CADRE_API_URL', 'http://cadre.test');
  });

  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it('calls cadre as the signed-in user', async () => {
    addFetchHandler(() => jsonResponse({ secret: 'cadre_new' }));
    const query = { note: 'lost laptop' };
    const read = await cadreFetch('/accounts/3/_rotate', {
      method: 'POST',
      query,
    });
    expect(read).toEqual({ secret: 'cadre_new' });
    const [url, init] = mockFetch.mock.calls[0];
    expect(String(url)).toBe(
      'http://cadre.test/api/1/accounts/3/_rotate?note=lost+laptop',
    );
    expect(init).toMatchObject({
      method: 'POST',
      cache: 'no-store',
      headers: { Authorization: 'Bearer cadre_dev' },
    });
  });

  it.each([
    {
      name: "cadre's error body",
      response: () =>
        jsonResponse(
          { detail: 'No enabled admin would remain', errors: [] },
          409,
        ),
      status: 409,
      detail: 'No enabled admin would remain',
    },
    {
      name: 'a body that is not JSON',
      response: () =>
        Promise.resolve(
          new Response('<html>', { status: 502, statusText: 'Bad Gateway' }),
        ),
      status: 502,
      detail: 'cadre answered 502 Bad Gateway',
    },
  ])('turns a refusal into a CadreError from $name', async (row) => {
    addFetchHandler(row.response);
    const call = cadreFetch('/accounts/1', { method: 'PATCH', body: {} });
    await expect(call).rejects.toBeInstanceOf(CadreError);
    await expect(call).rejects.toMatchObject({
      status: row.status,
      detail: row.detail,
    });
  });
});
