import { fireEvent, render, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import AccountsTable, {
  type AccountsView,
} from '@/components/admin/AccountsTable';
import { accounts } from '@/test/cadre';

const actions = vi.hoisted(() => ({
  setRolesAction: vi.fn(),
  setDisabledAction: vi.fn(),
  rotateSecretAction: vi.fn(),
}));

const router = vi.hoisted(() => ({ replace: vi.fn() }));

vi.mock('@/app/(admin)/admin/accounts/actions', () => actions);
vi.mock('next/navigation', () => ({ useRouter: () => router }));

const ALL: AccountsView = { kind: 'all', disabled: false };

function renderTable(view: AccountsView = ALL) {
  render(<AccountsTable accounts={accounts} view={view} />);
}

function names(): string[] {
  const rows = screen.getAllByRole('row').slice(1);
  return rows.map((row) => within(row).getAllByRole('cell')[0].textContent!);
}

function openMenu(name: string) {
  fireEvent.click(screen.getByRole('button', { name: `Actions for ${name}` }));
}

describe('AccountsTable', () => {
  it.each<[AccountsView, string[]]>([
    [ALL, ['ada #1', 'bob #2', 'wd-persons #3', 'regime-data #4']],
    [
      { kind: 'job', disabled: true },
      ['wd-persons #3', 'regime-data #4', 'abgeordnetenwatch #5'],
    ],
    [{ q: 'WD-', kind: 'job', disabled: true }, ['wd-persons #3']],
  ])('lists the accounts the URL view matches (%o)', (view, listed) => {
    renderTable(view);
    expect(names()).toEqual(listed);
  });

  it('links each filter to the view it switches to', () => {
    renderTable({ q: 'wd', kind: 'all', disabled: false });
    expect(screen.getByRole('link', { name: /Jobs/ })).toHaveAttribute(
      'href',
      '/admin/accounts?q=wd&kind=job',
    );
    expect(screen.getByRole('link', { name: /Jobs/ })).toHaveTextContent('2');
    expect(screen.getByRole('link', { name: 'Show disabled' })).toHaveAttribute(
      'href',
      '/admin/accounts?q=wd&disabled=1',
    );
    fireEvent.change(screen.getByLabelText('Search accounts'), {
      target: { value: 'regime' },
    });
    expect(names()).toEqual(['regime-data #4']);
    expect(router.replace).toHaveBeenCalledWith('/admin/accounts?q=regime', {
      scroll: false,
    });
  });

  it.each([
    ['wd-persons', true],
    ['bob', false],
  ])('offers Rotate secret… only for jobs (%s)', (name, offered) => {
    renderTable();
    openMenu(name);
    const row = screen.getByText(name).closest('tr')!;
    const rotate = within(row).queryByRole('button', {
      name: 'Rotate secret…',
    });
    expect(rotate !== null).toBe(offered);
  });

  it("shows cadre's refusal of a write in its dialog", async () => {
    actions.setRolesAction.mockResolvedValue({
      ok: false,
      detail: 'The change would leave no enabled admin',
    });
    renderTable();
    openMenu('ada');
    fireEvent.click(screen.getByRole('button', { name: 'Edit roles…' }));
    fireEvent.click(screen.getByLabelText(/^admin/));
    fireEvent.click(screen.getByRole('button', { name: 'Save roles' }));
    expect(
      await screen.findByText('The change would leave no enabled admin'),
    ).toBeVisible();
    const form = actions.setRolesAction.mock.calls[0][0] as FormData;
    expect(form.get('id')).toBe('1');
    expect(form.getAll('role')).toEqual([]);
  });
});
