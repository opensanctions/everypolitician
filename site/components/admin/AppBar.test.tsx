import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import AppBar from '@/components/admin/AppBar';
import { accounts, regimes } from '@/test/cadre';

vi.mock('next/navigation', () => ({ usePathname: () => '/admin/' }));

describe('AppBar', () => {
  it.each([
    [['admin'], true],
    [['data-viewer'], false],
    [['policy-editor'], false],
  ])('offers Accounts only to admin (%s)', (roles, offered) => {
    render(<AppBar me={{ ...accounts[0], roles }} regimes={regimes} />);
    const link = screen.queryByRole('link', { name: 'Accounts' });
    expect(link !== null).toBe(offered);
  });

  it('offers Regimes when the layout passes the regimes', () => {
    const { rerender } = render(<AppBar me={accounts[1]} regimes={regimes} />);
    expect(screen.getByRole('button', { name: 'Regimes' })).toBeInTheDocument();
    rerender(<AppBar me={accounts[1]} regimes={[]} />);
    expect(screen.queryByRole('button', { name: 'Regimes' })).toBeNull();
  });
});
