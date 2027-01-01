import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import PersonsTable from '@/components/admin/PersonsTable';
import type { PersonRead, TerritoryDetail } from '@/lib/cadre/types';

const STAMP = '2026-12-07T03:00:00Z';

function person(id: number, country_ids: number[]): PersonRead {
  return {
    id,
    label: `Person ${id}`,
    birth_date: null,
    death_date: null,
    status: 'active',
    out_of_scope_since: null,
    created_at: STAMP,
    updated_at: STAMP,
    changed_at: STAMP,
    records: [],
    country_ids,
  };
}

describe('PersonsTable', () => {
  it('links each country to the people of that country, and marks a person with none', () => {
    const germany = {
      id: 1,
      code: 'de',
      label: 'Germany',
      level: 'national',
      is_country: true,
      parent_id: null,
      status: 'active',
      dissolution_date: null,
      population: null,
      created_at: STAMP,
      updated_at: STAMP,
      changed_at: STAMP,
      records: [],
      facts: {},
    } as TerritoryDetail;
    render(
      <PersonsTable
        persons={[person(7, [1]), person(8, [])]}
        countries={new Map([[1, germany]])}
      />,
    );
    const [, first, second] = screen.getAllByRole('row');
    expect(
      within(first).getByRole('link', { name: /Germany/ }),
    ).toHaveAttribute('href', '/admin/people?territory=1');
    expect(within(second).getByText('none')).toBeInTheDocument();
  });
});
