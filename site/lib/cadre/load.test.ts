import { describe, expect, it, vi } from 'vitest';

import { CadreError } from '@/lib/cadre/errors';
import { resourceLoader } from '@/lib/cadre/load';

const fetched = vi.hoisted(() => vi.fn());
vi.mock('@/lib/cadre/client', () => ({ cadreFetch: fetched }));

describe('resourceLoader', () => {
  it.each<[string, unknown, object]>([
    ['7', { id: 7 }, { item: { id: 7 } }],
    ['x7', null, { refused: 'No territory x7.' }],
    ['8', new CadreError(404, 'Not found', []), { refused: 'No territory 8.' }],
    [
      '9',
      new CadreError(403, 'Forbidden', []),
      { refused: 'Reading territories needs data-viewer.' },
    ],
  ])('loads %s or says why not', async (id, answer, loaded) => {
    fetched.mockReset();
    if (answer instanceof Error) fetched.mockRejectedValue(answer);
    else fetched.mockResolvedValue(answer);
    const load = resourceLoader('/territories', 'territory');
    expect(await load(id)).toEqual(loaded);
  });

  it('throws what is not a refusal', async () => {
    fetched.mockRejectedValue(new CadreError(500, 'Boom', []));
    const load = resourceLoader('/territories', 'territory');
    await expect(load('3')).rejects.toThrow();
  });
});
