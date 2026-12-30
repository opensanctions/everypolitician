import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import {
  createPositionAction,
  searchPositionsAction,
} from '@/app/(admin)/admin/positions/actions';
import { searchTerritoriesAction } from '@/app/(admin)/admin/territories/actions';
import NewPositionButton from '@/components/admin/NewPositionButton';

const push = vi.hoisted(() => vi.fn());
vi.mock('next/navigation', () => ({ useRouter: () => ({ push }) }));
vi.mock('@/app/(admin)/admin/positions/actions', () => ({
  createPositionAction: vi.fn(),
  searchPositionsAction: vi.fn(),
}));
vi.mock('@/app/(admin)/admin/territories/actions', () => ({
  searchTerritoriesAction: vi.fn(),
}));

const GERMANY = {
  id: 3,
  code: 'de',
  label: 'Germany',
  level: 'national',
  status: 'active',
} as const;

afterEach(() => vi.useRealTimers());

async function open(territory: typeof GERMANY | null) {
  vi.useFakeTimers();
  render(<NewPositionButton territory={territory} />);
  fireEvent.click(screen.getByRole('button', { name: 'New position' }));
  await act(() => vi.advanceTimersByTimeAsync(0));
}

async function type(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
  await act(() => vi.advanceTimersByTimeAsync(250));
}

function create() {
  return screen.getByRole('button', { name: 'Create and open' });
}

describe('NewPositionButton', () => {
  it('lists what cadre holds under the typed name, each linked to its page', async () => {
    vi.mocked(searchPositionsAction).mockResolvedValue([
      {
        id: 5,
        label: 'Federal Minister of Finance',
        position_type_code: 'government.minister',
        status: 'active',
        territory: { code: 'de', label: 'Germany' },
      },
    ]);
    await open(GERMANY);
    await type('Name', 'Minister of Finance');
    expect(searchPositionsAction).toHaveBeenCalledWith('Minister of Finance');
    expect(
      screen.getByRole('link', { name: /Federal Minister of Finance/ }),
    ).toHaveAttribute('href', '/admin/positions/5');
  });

  it('creates only once it has a name and a picked territory', async () => {
    vi.mocked(searchPositionsAction).mockResolvedValue([]);
    vi.mocked(searchTerritoriesAction).mockResolvedValue([GERMANY]);
    await open(null);
    await type('Name', 'Minister of Finance');
    expect(create()).toBeDisabled();
    await type('Territory', 'germany');
    fireEvent.click(screen.getByRole('button', { name: /Germany/ }));
    expect(create()).toBeEnabled();
  });

  it('starts from the given territory and opens the page it creates', async () => {
    vi.mocked(searchPositionsAction).mockResolvedValue([]);
    vi.mocked(createPositionAction).mockResolvedValue({
      ok: true,
      href: '/admin/positions/9/',
    });
    await open(GERMANY);
    expect(screen.getByRole('button', { name: /Germany/ })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await type('Name', 'Minister of Finance');
    fireEvent.click(create());
    await act(() => vi.advanceTimersByTimeAsync(0));
    const form = vi.mocked(createPositionAction).mock.calls[0][0];
    expect(form.get('name')).toBe('Minister of Finance');
    expect(form.get('territory')).toBe('3');
    expect(push).toHaveBeenCalledWith('/admin/positions/9/');
  });
});
