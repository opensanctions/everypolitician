import { describe, expect, it } from 'vitest';

import type { SearchValue } from '@/lib/admin/view';
import { parsePersonsView, personsHref } from '@/lib/cadre/persons';

describe('persons view', () => {
  it.each<[Record<string, SearchValue>, string]>([
    [{}, '/admin/people/'],
    [{ status: 'grace' }, '/admin/people/?status=grace'],
    [{ q: ' merkel ', offset: '0' }, '/admin/people/?q=merkel'],
    [{ q: ['Q567', 'x'], offset: '20' }, '/admin/people/?q=Q567&offset=20'],
    [{ offset: 'next' }, '/admin/people/'],
    [
      { sort: 'created', order: 'asc', offset: '20' },
      '/admin/people/?sort=created&order=asc&offset=20',
    ],
    [
      { status: ['lapsed', 'gone'], territory: ['190', 'x'] },
      '/admin/people/?status=lapsed&territory=190',
    ],
  ])('reads %o from the URL and links it back as %s', (params, href) => {
    expect(personsHref(parsePersonsView(params))).toBe(href);
  });
});
