import { render, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import AppBar from '@/components/admin/AppBar';
import { accounts, regimes } from '@/test/cadre';

vi.mock('next/navigation', () => ({ usePathname: () => '/admin/' }));

describe('AppBar', () => {
  it.each([
    [['admin'], ['People', 'Positions', 'Bodies', 'Territories', 'Accounts']],
    [['data-viewer'], ['People', 'Positions', 'Bodies', 'Territories']],
    [['policy-editor'], ['People', 'Positions', 'Bodies', 'Territories']],
    [[], []],
  ])('offers each section to the roles that read it (%s)', (roles, offered) => {
    render(<AppBar me={{ ...accounts[0], roles }} regimes={regimes} />);
    const nav = screen.getByRole('navigation', { name: 'Main' });
    const links = within(nav).queryAllByRole('link');
    expect(links.map((link) => link.textContent)).toEqual(offered);
  });

  it('offers Regimes when the layout passes the regimes', () => {
    const { rerender } = render(<AppBar me={accounts[1]} regimes={regimes} />);
    expect(screen.getByRole('button', { name: 'Regimes' })).toBeInTheDocument();
    rerender(<AppBar me={accounts[1]} regimes={[]} />);
    expect(screen.queryByRole('button', { name: 'Regimes' })).toBeNull();
  });
});
