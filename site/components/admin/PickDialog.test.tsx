import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import PickDialog, { type PickOption } from '@/components/admin/PickDialog';
import type { ActionResult } from '@/lib/admin/actions';

const OPTIONS: PickOption[] = [
  { key: 'a', code: 'a', label: 'Alpha' },
  { key: 'b', code: 'b', label: 'Beta' },
];

function renderDialog(
  onPick: (key: string | null) => Promise<ActionResult>,
  current: string | null = 'a',
) {
  const onClose = vi.fn();
  render(
    <PickDialog
      title="Pick"
      searchLabel="Search"
      query=""
      onQuery={() => {}}
      options={OPTIONS}
      current={current}
      empty="None."
      submit="Set"
      clear="Clear"
      onPick={onPick}
      onClose={onClose}
    />,
  );
  return onClose;
}

function option(name: RegExp) {
  return screen.getByRole('button', { name });
}

describe('PickDialog', () => {
  it('starts on the current value and sets only another one', async () => {
    const onPick = vi.fn(async () => ({ ok: true }) as const);
    const onClose = renderDialog(onPick);
    expect(option(/Alpha/)).toHaveAttribute('aria-pressed', 'true');
    expect(option(/Alpha/)).toHaveTextContent('current');
    expect(screen.getByRole('button', { name: 'Set' })).toBeDisabled();

    fireEvent.click(option(/Beta/));
    fireEvent.click(screen.getByRole('button', { name: 'Set' }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(onPick).toHaveBeenCalledWith('b');
  });

  it('writes null to clear a set value', async () => {
    const onPick = vi.fn(async () => ({ ok: true }) as const);
    renderDialog(onPick);
    fireEvent.click(screen.getByRole('button', { name: 'Clear' }));
    await waitFor(() => expect(onPick).toHaveBeenCalledWith(null));
  });

  it('offers no clearing when nothing is set', () => {
    renderDialog(vi.fn(), null);
    expect(screen.queryByRole('button', { name: 'Clear' })).toBeNull();
  });

  it('shows the refusal and stays open', async () => {
    const onPick = vi.fn(
      async () => ({ ok: false, detail: 'Unknown type' }) as const,
    );
    const onClose = renderDialog(onPick);
    fireEvent.click(option(/Beta/));
    fireEvent.click(screen.getByRole('button', { name: 'Set' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Unknown type');
    expect(onClose).not.toHaveBeenCalled();
  });
});
