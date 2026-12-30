import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { writeFactsAction } from '@/app/(admin)/admin/facts/actions';
import TenureDialog from '@/components/admin/TenureDialog';
import type { TenureView } from '@/lib/cadre/tenures';
import type { PersonDetail, PositionDetail } from '@/lib/cadre/types';

vi.mock('next/navigation', () => ({ useRouter: () => ({ replace: vi.fn() }) }));
vi.mock('@/app/(admin)/admin/facts/actions', () => ({
  writeFactsAction: vi.fn(),
}));
vi.mock('@/app/(admin)/admin/tenures/actions', () => ({
  deleteTenureAction: vi.fn(),
}));

const STAMP = '2026-12-07T03:00:00Z';

const VIEW: TenureView = {
  tenure: {
    id: 48812,
    person: { namespace: 'mysociety-ep', key: '5f6a1c2e-merz' },
    person_id: 88,
    position: { namespace: 'ep', key: '1204' },
    position_id: 1204,
    start_date: '2025-03-25',
    end_date: null,
    term_start: '2025-03-25',
    term_end: null,
    declaration_date: null,
    ended_on: null,
    status: 'current',
    created_at: STAMP,
    updated_at: STAMP,
    changed_at: STAMP,
    records: [
      {
        namespace: 'mysociety-ep',
        key: 'tenure-b9f3c1',
        created_at: STAMP,
        updated_at: STAMP,
      },
      { namespace: 'ep', key: '48812', created_at: STAMP, updated_at: STAMP },
    ],
    facts: {},
  },
  person: { id: 88, label: 'Friedrich Merz' } as PersonDetail,
  position: {
    id: 1204,
    label: 'Member of the Bundestag',
  } as PositionDetail,
  authors: {},
  values: { types: {}, labels: {}, languages: {}, territories: {} },
  edit: {
    me: 1,
    properties: [
      { name: 'startDate', label: 'Start date', type: 'date', format: null },
    ],
    languages: [],
  },
};

describe('TenureDialog', () => {
  it('names who held what in its title, and shows the picked dates, each saying what it is picked from', () => {
    render(
      <TenureDialog view={VIEW} closeHref="/admin/positions/1204/holders/" />,
    );
    expect(
      screen.getByRole('dialog', {
        name: 'Tenure: Friedrich Merz as Member of the Bundestag',
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('link', { name: 'Friedrich Merz' }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('link', { name: 'Member of the Bundestag' }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('img', {
        name: 'Computed: Picked from the startDate facts: the earliest of the most precise values',
      }),
    ).toBeInTheDocument();
    expect(screen.getAllByRole('img', { name: /^Computed:/ })).toHaveLength(5);
    expect(screen.getByText('open')).toBeInTheDocument();
  });

  it('adds facts to the tenure’s own record', async () => {
    vi.mocked(writeFactsAction).mockResolvedValue({ ok: true });
    render(
      <TenureDialog view={VIEW} closeHref="/admin/positions/1204/holders/" />,
    );
    expect(screen.getByLabelText('Record')).toHaveValue('ep/48812');
    fireEvent.change(screen.getByRole('combobox', { name: 'Property 1' }), {
      target: { value: 'endDate' },
    });
    fireEvent.change(screen.getByLabelText('Value 1'), {
      target: { value: '2025-09' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Add 1 fact' }));
    await vi.waitFor(() => expect(writeFactsAction).toHaveBeenCalled());
    const form = vi.mocked(writeFactsAction).mock.calls[0][0];
    expect(form.get('resource')).toBe('tenure');
    expect(form.getAll('value')).toEqual(['2025-09']);
  });
});
