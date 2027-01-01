import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import TerritoriesTable from '@/components/admin/TerritoriesTable';
import type { TerritoryDetail, TerritoryRead } from '@/lib/cadre/types';

const STAMP = '2026-12-07T03:00:00Z';

function territory(
  id: number,
  change: Partial<TerritoryRead> = {},
): TerritoryRead {
  return {
    id,
    code: null,
    label: `Territory ${id}`,
    level: 'regional',
    is_country: false,
    parent_id: null,
    status: 'active',
    dissolution_date: null,
    population: null,
    created_at: STAMP,
    updated_at: STAMP,
    changed_at: STAMP,
    records: [],
    ...change,
  };
}

describe('TerritoriesTable', () => {
  it('links a parent to its children and marks the top level and an unknown population', () => {
    const germany = {
      ...territory(1, { code: 'de', label: 'Germany', level: 'national' }),
      facts: {},
    } as TerritoryDetail;
    render(
      <TerritoriesTable
        territories={[
          territory(1, { code: 'de', label: 'Germany', population: 83445000 }),
          territory(2, { label: 'Bavaria', parent_id: 1 }),
          territory(3, { label: 'Upper Bavaria', parent_id: 9 }),
        ]}
        parents={new Map([[1, germany]])}
        parentHref={(id) => `/admin/territories/?parent=${id}`}
      />,
    );
    const [top, child, unlabelled] = screen.getAllByRole('row').slice(1);
    expect(top).toHaveTextContent('top level');
    expect(top).toHaveTextContent('83,445,000');
    expect(
      within(child).getByRole('link', { name: /Germany/ }),
    ).toHaveAttribute(
      'href',
      expect.stringMatching(/^\/admin\/territories\/?\?parent=1$/),
    );
    expect(child).toHaveTextContent('unknown');
    expect(unlabelled).toHaveTextContent('#9');
    expect(unlabelled).not.toHaveTextContent('top level');
  });
});
