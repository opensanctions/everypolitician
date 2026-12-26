import { describe, expect, it } from 'vitest';

import type { SearchValue } from '@/lib/admin/view';
import { parsePositionsView, positionsHref } from '@/lib/cadre/positions';

describe('positions view', () => {
  it.each<[Record<string, SearchValue>, string]>([
    [{}, '/admin/positions/'],
    [{ q: ' bundes ', offset: '0' }, '/admin/positions/?q=bundes'],
    [
      { aligned: 'false', status: ['dissolved', 'gone'], offset: '50' },
      '/admin/positions/?aligned=false&status=dissolved&offset=50',
    ],
    [
      {
        type: ['government.head', 'legislature.member'],
        territory: ['3', 'x'],
      },
      '/admin/positions/?type=government.head&type=legislature.member&territory=3',
    ],
    [{ aligned: 'yes', body: '12', offset: '-5' }, '/admin/positions/?body=12'],
  ])('reads %o from the URL and links it back as %s', (params, href) => {
    const view = parsePositionsView(params);
    expect(positionsHref(view)).toBe(href);
  });
});
