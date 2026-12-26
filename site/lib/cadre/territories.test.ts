import { describe, expect, it } from 'vitest';

import type { SearchValue } from '@/lib/admin/view';
import { parseTerritoriesView, territoriesHref } from '@/lib/cadre/territories';

describe('territories view', () => {
  it.each<[Record<string, SearchValue>, string]>([
    [{}, '/admin/territories/'],
    [{ q: ' baden ', offset: '0' }, '/admin/territories/?q=baden'],
    [
      { level: ['regional', 'county'], parent: ['3', 'x'], offset: '50' },
      '/admin/territories/?level=regional&parent=3&offset=50',
    ],
    [{ level: 'national', offset: '-5' }, '/admin/territories/?level=national'],
  ])('reads %o from the URL and links it back as %s', (params, href) => {
    expect(territoriesHref(parseTerritoriesView(params))).toBe(href);
  });
});
