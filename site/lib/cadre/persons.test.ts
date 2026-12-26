import { describe, expect, it } from 'vitest';

import type { SearchValue } from '@/lib/admin/view';
import { parsePersonsView, personsHref } from '@/lib/cadre/persons';

describe('persons view', () => {
  it.each<[Record<string, SearchValue>, string]>([
    [{}, '/admin/people/'],
    [{ status: 'pending' }, '/admin/people/?status=pending'],
    [{ q: ' merkel ', offset: '0' }, '/admin/people/?q=merkel'],
    [{ q: ['Q567', 'x'], offset: '20' }, '/admin/people/?q=Q567&offset=20'],
    [{ offset: 'next' }, '/admin/people/'],
    [
      { sort: 'created', order: 'asc', offset: '20' },
      '/admin/people/?sort=created&order=asc&offset=20',
    ],
    [
      { status: ['removed', 'gone'], territory: ['190', 'x'] },
      '/admin/people/?status=removed&territory=190',
    ],
  ])('reads %o from the URL and links it back as %s', (params, href) => {
    expect(personsHref(parsePersonsView(params))).toBe(href);
  });
});
