import { fireEvent, render, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import AccountsTable from '@/components/admin/AccountsTable';
import { accounts } from '@/test/cadre';

const actions = vi.hoisted(() => ({
  saveRolesAction: vi.fn(),
  setDisabledAction: vi.fn(),
  rotateAction: vi.fn(),
}));

vi.mock('@/app/(admin)/admin/accounts/actions', () => actions);

function names(): string[] {
  const rows = screen.getAllByRole('row').slice(1);
  return rows.map((row) => within(row).getAllByRole('cell')[0].textContent!);
}

function openMenu(name: string) {
  fireEvent.click(screen.getByRole('button', { name: `Actions for ${name}` }));
}

describe('AccountsTable', () => {
  it('lists the accounts the search, kind and disabled filters match', () => {
    render(<AccountsTable accounts={accounts} />);
    expect(names()).toEqual([
      'ada #1',
      'bob #2',
      'wd-persons #3',
      'regime-data #4',
    ]);
    fireEvent.click(screen.getByLabelText('Show disabled'));
    expect(names()).toContain('abgeordnetenwatch #5');
    fireEvent.click(screen.getByRole('button', { name: /Jobs/ }));
    expect(names()).toEqual([
      'wd-persons #3',
      'regime-data #4',
      'abgeordnetenwatch #5',
    ]);
    fireEvent.change(screen.getByLabelText('Search accounts'), {
      target: { value: 'WD-' },
    });
    expect(names()).toEqual(['wd-persons #3']);
  });

  it.each([
    ['wd-persons', true],
    ['bob', false],
  ])('offers Rotate secret… only for jobs (%s)', (name, offered) => {
    render(<AccountsTable accounts={accounts} />);
    openMenu(name);
    const row = screen.getByText(name).closest('tr')!;
    const rotate = within(row).queryByRole('button', {
      name: 'Rotate secret…',
    });
    expect(rotate !== null).toBe(offered);
  });

  it("shows cadre's refusal of a write in its dialog", async () => {
    actions.saveRolesAction.mockResolvedValue({
      ok: false,
      detail: 'The change would leave no enabled admin',
    });
    render(<AccountsTable accounts={accounts} />);
    openMenu('ada');
    fireEvent.click(screen.getByRole('button', { name: 'Edit roles…' }));
    fireEvent.click(screen.getByLabelText(/^admin/));
    fireEvent.click(screen.getByRole('button', { name: 'Save roles' }));
    expect(
      await screen.findByText('The change would leave no enabled admin'),
    ).toBeVisible();
    const form = actions.saveRolesAction.mock.calls[0][1] as FormData;
    expect(form.get('id')).toBe('1');
    expect(form.getAll('role')).toEqual([]);
  });
});
