import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { searchTerritoriesAction } from '@/app/(admin)/admin/territories/actions';
import TerritoryFilterMenu from '@/components/admin/TerritoryFilterMenu';

vi.mock('@/app/(admin)/admin/territories/actions', () => ({
  searchTerritoriesAction: vi.fn(),
}));

afterEach(() => vi.useRealTimers());

describe('TerritoryFilterMenu', () => {
  it('links each hit to the list filtered to it, keeping the other filters', async () => {
    vi.useFakeTimers();
    vi.mocked(searchTerritoriesAction).mockResolvedValue([
      {
        id: 7,
        code: 'de',
        label: 'Germany',
        level: 'national',
        status: 'active',
      },
    ]);
    render(
      <TerritoryFilterMenu
        path="/admin/people/"
        params={{ q: 'scholz', status: ['active'] }}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Territory' }));
    fireEvent.change(screen.getByLabelText('Search territories'), {
      target: { value: 'germ' },
    });
    await act(() => vi.advanceTimersByTimeAsync(250));
    expect(screen.getByRole('link', { name: /Germany/ })).toHaveAttribute(
      'href',
      expect.stringMatching(
        /^\/admin\/people\/?\?q=scholz&status=active&territory=7$/,
      ),
    );
  });
});
