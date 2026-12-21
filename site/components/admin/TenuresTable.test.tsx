import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import TenuresTable from '@/components/admin/TenuresTable';
import type {
  PersonDetail,
  PositionDetail,
  TenureRead,
  TerritoryDetail,
} from '@/lib/cadre/types';

const STAMP = '2026-12-07T03:00:00Z';

function tenure(id: number, change: Partial<TenureRead>): TenureRead {
  return {
    id,
    person: { namespace: 'ep', key: '88' },
    person_id: 88,
    position: { namespace: 'ep', key: '1' },
    position_id: 1,
    start_date: null,
    end_date: null,
    term_start: null,
    term_end: null,
    declaration_date: null,
    ended_on: null,
    status: 'unknown',
    created_at: STAMP,
    updated_at: STAMP,
    changed_at: STAMP,
    records: [],
    ...change,
  };
}

const chancellor = {
  id: 1,
  label: 'Federal Chancellor',
  territory_id: 190,
} as PositionDetail;
const germany = { id: 190, code: 'de', label: 'Germany' } as TerritoryDetail;

describe('TenuresTable', () => {
  it('links the position held and its territory, and shows when, by term or inferred end if need be', () => {
    render(
      <TenuresTable
        tenures={[
          tenure(1, {
            start_date: '2005-11-22',
            end_date: '2021-12-08',
            status: 'ended',
          }),
          tenure(2, { start_date: '2025-05-06', status: 'current' }),
          tenure(4, { term_start: '2015-03-23' }),
          tenure(5, { term_start: '2017-10-24', ended_on: '2021-10-26' }),
          tenure(3, {
            position_id: null,
            position: { namespace: 'wikidata', key: 'Q4970706' },
          }),
        ]}
        positions={new Map([[1, chancellor]])}
        territories={new Map([[190, germany]])}
        tenureHref={(id) => `?tenure=${id}`}
      />,
    );
    const [ended, current, term, inferred, unresolved] = screen
      .getAllByRole('row')
      .slice(1);
    expect(
      within(ended).getByRole('link', { name: 'Federal Chancellor' }),
    ).toHaveAttribute(
      'href',
      expect.stringMatching(/^\/admin\/positions\/1\/?$/),
    );
    expect(
      within(ended).getByRole('link', { name: /Germany/ }),
    ).toBeInTheDocument();
    expect(ended).toHaveTextContent('2005-11-22');
    expect(ended).toHaveTextContent('2021-12-08');
    expect(current).toHaveTextContent('open');
    expect(ended).not.toHaveTextContent('term');
    expect(term).toHaveTextContent('2015-03-23 term');
    expect(inferred).toHaveTextContent('2021-10-26 inferred');
    expect(unresolved).toHaveTextContent('wikidata/Q4970706');
    expect(unresolved).toHaveTextContent('unknown');
  });

  it('names the holder on a position, with the sources and a link to the tenure', () => {
    const merkel = {
      id: 88,
      label: 'Angela Merkel',
      status: 'pending',
    } as PersonDetail;
    const record = (namespace: string, key: string) => ({
      namespace,
      key,
      created_at: STAMP,
      updated_at: STAMP,
    });
    render(
      <TenuresTable
        tenures={[
          tenure(7, {
            status: 'current',
            records: [
              record('ep', '7'),
              record('mysociety-ep', 'tenure-b9f3c1'),
              record('wd-tenures', 'Q567-2005'),
            ],
          }),
        ]}
        persons={new Map([[88, merkel]])}
        tenureHref={(id) => `?tenure=${id}`}
      />,
    );
    const row = screen.getAllByRole('row')[1];
    expect(
      within(row).getByRole('link', { name: 'Angela Merkel' }),
    ).toHaveAttribute(
      'href',
      expect.stringMatching(/^\/admin\/people\/88\/?$/),
    );
    expect(row).toHaveTextContent('mysociety-ep, wd-tenures');
    expect(within(row).getByText('pending')).toHaveClass('badge');
    expect(within(row).getByText('current')).toBeInTheDocument();
    expect(
      within(row).getByRole('link', { name: 'Open tenure 7' }),
    ).toHaveAttribute('href', '?tenure=7');
  });
});
