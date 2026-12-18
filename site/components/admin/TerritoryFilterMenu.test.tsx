import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { searchTerritoriesAction } from '@/app/(admin)/admin/territories/actions';
import TerritoryFilterMenu from '@/components/admin/TerritoryFilterMenu';

vi.mock('@/app/(admin)/admin/territories/actions', () => ({
  searchTerritoriesAction: vi.fn(),
}));

afterEach(() => vi.useRealTimers());

describe('TerritoryFilterMenu', () => {
  it.each([
    {
      chip: 'Territory',
      props: {
        path: '/admin/people/',
        params: { q: 'scholz', status: ['active'] },
      },
      href: /^\/admin\/people\/?\?q=scholz&status=active&territory=7$/,
    },
    {
      chip: 'Parent',
      props: {
        label: 'Parent',
        name: 'parent',
        path: '/admin/territories/',
        params: { level: ['regional'] },
      },
      href: /^\/admin\/territories\/?\?level=regional&parent=7$/,
    },
  ])(
    'links each hit to the list filtered to it by $chip, keeping the other filters',
    async ({ chip, props, href }) => {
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
      render(<TerritoryFilterMenu {...props} />);
      fireEvent.click(screen.getByRole('button', { name: chip }));
      fireEvent.change(screen.getByLabelText('Search territories'), {
        target: { value: 'germ' },
      });
      await act(() => vi.advanceTimersByTimeAsync(250));
      expect(screen.getByRole('link', { name: /Germany/ })).toHaveAttribute(
        'href',
        expect.stringMatching(href),
      );
    },
  );
});
