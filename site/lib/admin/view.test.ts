import { describe, expect, it } from 'vitest';

import {
  among,
  ints,
  offset,
  offsetHref,
  sort,
  text,
  texts,
  viewHref,
  type SearchValue,
  type ViewParams,
} from '@/lib/admin/view';

describe('view', () => {
  it.each<[ViewParams, string]>([
    [{}, '/admin/positions'],
    [{ q: undefined, offset: undefined }, '/admin/positions'],
    [{ q: '' }, '/admin/positions'],
    [{ q: 'bundes tag' }, '/admin/positions?q=bundes+tag'],
    [
      { territory: [3, 7], aligned: 'false' },
      '/admin/positions?territory=3&territory=7&aligned=false',
    ],
    [{ status: [], offset: 50 }, '/admin/positions?offset=50'],
  ])('viewHref builds %o into %s', (params, href) => {
    expect(viewHref('/admin/positions', params)).toBe(href);
  });

  it.each<[SearchValue, string | undefined, string[], number[], number]>([
    [undefined, undefined, [], [], 0],
    ['', undefined, [], [], 0],
    [' 12 ', '12', ['12'], [12], 12],
    [['3', 'x', '7'], '3', ['3', 'x', '7'], [3, 7], 3],
    ['-1', '-1', ['-1'], [], 0],
    ['abc', 'abc', ['abc'], [], 0],
  ])(
    'reads %o as text %o, texts %o, ints %o and offset %i',
    (value, first, all, ids, start) => {
      expect(text(value)).toBe(first);
      expect(texts(value)).toEqual(all);
      expect(ints(value)).toEqual(ids);
      expect(offset(value)).toBe(start);
    },
  );

  it('keeps only the allowed values', () => {
    const statuses = ['active', 'dissolved'] as const;
    expect(among(['dissolved', 'gone', 'active'], statuses)).toEqual([
      'dissolved',
      'active',
    ]);
    expect(among(undefined, statuses)).toEqual([]);
  });

  it.each<[SearchValue, string | undefined]>([
    [undefined, undefined],
    ['changed', undefined],
    ['newest', undefined],
    [['label', 'created'], 'label'],
  ])('reads sort %o as %o, the default left out', (value, read) => {
    expect(sort(value)).toBe(read);
  });

  it.each<[number, string]>([
    [0, '/admin/territories/4/children/'],
    [20, '/admin/territories/4/children/?offset=20'],
  ])('pages a tab to offset %d at %s', (at, href) => {
    expect(offsetHref('/admin/territories/4/children/')(at)).toBe(href);
  });
});
