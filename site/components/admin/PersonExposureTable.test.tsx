import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import PersonExposureTable from '@/components/admin/PersonExposureTable';
import { personExposureRows } from '@/lib/cadre/exposure';
import type {
  PersonExposure,
  PositionDetail,
  RuleWindow,
  TenureExposure,
  TenureRead,
} from '@/lib/cadre/types';
import { rule } from '@/test/cadre';

const POSITIONS = new Map<number, PositionDetail>([
  [1, { id: 1, label: 'Federal Chancellor' } as PositionDetail],
  [2, { id: 2, label: 'Member of the Bundestag' } as PositionDetail],
  [3, { id: 3, label: 'Minister of Finance' } as PositionDetail],
]);

const RULES = new Map(
  [
    rule('EU-1', null, [], { max_retention: 1826 }),
    rule('GB-1', null, [], { regime_code: 'GB-MLR' }),
  ].map((r) => [r.code, r]),
);

function window(
  rule: string,
  state: RuleWindow['state'],
  exposed_until: string | null = null,
  retained_until: string | null = null,
): RuleWindow {
  const regime = rule.startsWith('EU') ? 'EU-AMLR' : 'GB-MLR';
  return { rule, regime, state, exposed_until, retained_until };
}

function held(
  tenure: number,
  position: number,
  ended_on: string | null,
  windows: RuleWindow[],
): [TenureExposure, TenureRead] {
  return [
    {
      tenure,
      as_of: '2026-12-13',
      position: {
        position,
        status: 'active',
        rules: [],
        regimes: [],
        topics: [],
        retention: null,
      },
      status: ended_on ? 'ended' : 'current',
      ended_on,
      windows,
      retention: null,
    },
    {
      id: tenure,
      start_date: '2017-10-24',
      term_start: null,
      ended_on,
    } as TenureRead,
  ];
}

function show(tenures: [TenureExposure, TenureRead][]) {
  const exposure = {
    person: 88,
    as_of: '2026-12-13',
    discarded: null,
    regimes: [],
    retained: true,
    retained_until: null,
    tenures: tenures.map(([e]) => e),
  } as PersonExposure;
  const rows = personExposureRows(
    exposure,
    tenures.map(([, t]) => t),
    RULES,
    (id) => POSITIONS.get(id)?.label ?? '',
  );
  render(
    <PersonExposureTable
      rows={rows}
      positions={POSITIONS}
      tenureHref={(id) => `?tenure=${id}`}
    />,
  );
  return screen.getAllByRole('row').slice(1);
}

describe('PersonExposureTable', () => {
  it('shows each position under each regime by its strongest tenure', () => {
    const [eu, gb] = show([
      held(1, 1, '2019-12-31', [
        window('EU-1', 'lapsed', '2020-12-30', '2024-12-30'),
        window('GB-1', 'exposed'),
      ]),
      held(2, 1, '2025-05-06', [
        window('EU-1', 'retained', '2026-05-06', '2030-05-06'),
        window('GB-1', 'exposed'),
      ]),
    ]);
    expect(within(eu).getByRole('link', { name: 'EU-AMLR' })).toBeVisible();
    expect(eu).toHaveTextContent('Federal Chancellor');
    expect(eu).toHaveTextContent('retained');
    expect(eu).toHaveTextContent('2026-05-06');
    expect(eu).toHaveTextContent('2030-05-06');
    expect(within(eu).getByRole('link', { name: '2017–25' })).toHaveAttribute(
      'href',
      '?tenure=2',
    );
    expect(within(gb).getByRole('link', { name: 'GB-MLR' })).toBeVisible();
    expect(gb).toHaveTextContent('exposed');
    expect(gb).toHaveTextContent('no time limit');
  });

  it('folds the positions a regime no longer covers into one row', () => {
    const [current, lapsed] = show([
      held(1, 1, null, [window('EU-1', 'exposed')]),
      held(2, 2, '2010', [
        window('EU-1', 'lapsed', '2011-12-31', '2015-12-31'),
      ]),
      held(3, 3, '2009', [
        window('EU-1', 'lapsed', '2010-12-31', '2014-12-31'),
      ]),
    ]);
    expect(current).toHaveTextContent('Federal Chancellor');
    expect(lapsed).toHaveTextContent(
      'Lapsed: Member of the Bundestag; Minister of Finance',
    );
  });

  it('reads a tenure still held as periods after leaving office', () => {
    const [row] = show([held(1, 1, null, [window('EU-1', 'exposed')])]);
    expect(row).toHaveTextContent('leaving office + 1 year');
    expect(row).toHaveTextContent('leaving office + 5 years');
    expect(within(row).getByRole('link', { name: '2017–' })).toBeVisible();
  });

  it('greys phases that repeat the row above', () => {
    const [first, second] = show([
      held(1, 1, null, [window('EU-1', 'exposed')]),
      held(2, 2, null, [window('EU-1', 'exposed')]),
    ]);
    expect(within(first).getByText('leaving office + 1 year')).not.toHaveClass(
      'text-body-tertiary',
    );
    expect(within(second).getByText('leaving office + 1 year')).toHaveClass(
      'text-body-tertiary',
    );
  });
});
