import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { searchTerritoriesAction } from '@/app/(admin)/admin/territories/actions';
import TerritoryPickDialog from '@/components/admin/TerritoryPickDialog';

vi.mock('@/app/(admin)/admin/territories/actions', () => ({
  searchTerritoriesAction: vi.fn(),
}));

function territory(id: number, label: string) {
  return {
    id,
    label,
    code: null,
    level: 'regional',
    status: 'active',
  } as const;
}

afterEach(() => vi.useRealTimers());

describe('TerritoryPickDialog', () => {
  it('starts empty and keeps a late answer from replacing a newer one', async () => {
    vi.useFakeTimers();
    const answers: Record<string, (hits: unknown) => void> = {};
    vi.mocked(searchTerritoriesAction).mockImplementation(
      (q) => new Promise((resolve) => (answers[q] = resolve as never)),
    );
    render(
      <TerritoryPickDialog
        title="Parent territory"
        current={null}
        submit="Set parent"
        notePlaceholder="Why"
        hidden={{ id: '1' }}
        action={vi.fn()}
        onClose={() => {}}
      />,
    );
    expect(screen.getByText(/Start typing/)).toBeVisible();
    const search = screen.getByLabelText('Search territories');
    fireEvent.change(search, { target: { value: 'bay' } });
    await act(() => vi.advanceTimersByTimeAsync(250));
    fireEvent.change(search, { target: { value: 'bad' } });
    await act(() => vi.advanceTimersByTimeAsync(250));
    await act(async () => answers.bad([territory(2, 'Baden-Württemberg')]));
    await act(async () => answers.bay([territory(1, 'Bavaria')]));
    expect(screen.getByText('Baden-Württemberg')).toBeVisible();
    expect(screen.queryByText('Bavaria')).toBeNull();
  });
});
