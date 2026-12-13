import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import type { Action } from '@/components/admin/ActionForm';
import PickDialog, { type PickOption } from '@/components/admin/PickDialog';

const OPTIONS: PickOption[] = [
  { key: 'a', code: 'a', label: 'Alpha' },
  { key: 'b', code: 'b', label: 'Beta' },
];

function renderDialog(action: Action, current: string | null = 'a') {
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
      clear="Clear"
      submit="Set"
      notePlaceholder="Why"
      hidden={{ id: '7' }}
      action={action}
      onClose={onClose}
    />,
  );
  return onClose;
}

function option(name: RegExp) {
  return screen.getByRole('button', { name });
}

function sent(action: ReturnType<typeof vi.fn>): FormData {
  return action.mock.calls[0][0] as FormData;
}

describe('PickDialog', () => {
  it('starts on the current value and writes only another one, with the note', async () => {
    const action = vi.fn(async () => ({ ok: true }) as const);
    const onClose = renderDialog(action);
    expect(option(/Alpha/)).toHaveAttribute('aria-pressed', 'true');
    expect(option(/Alpha/)).toHaveTextContent('current');
    expect(screen.getByRole('button', { name: 'Set' })).toBeDisabled();

    fireEvent.click(option(/Beta/));
    fireEvent.change(screen.getByLabelText(/Note/), {
      target: { value: 'seen in the gazette' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Set' }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(sent(action).get('id')).toBe('7');
    expect(sent(action).get('value')).toBe('b');
    expect(sent(action).get('note')).toBe('seen in the gazette');
  });

  it.each([
    ['a', true],
    [null, false],
  ])(
    'offers clearing, as an empty value, only when a value is set (%s)',
    async (current, offered) => {
      const action = vi.fn(async () => ({ ok: true }) as const);
      renderDialog(action, current);
      const clear = screen.queryByRole('button', { name: 'Clear' });
      expect(clear !== null).toBe(offered);
      if (!clear) return;
      fireEvent.click(clear);
      fireEvent.click(screen.getByRole('button', { name: 'Set' }));
      await waitFor(() => expect(action).toHaveBeenCalled());
      expect(sent(action).get('value')).toBe('');
    },
  );

  it('shows the refusal and stays open', async () => {
    const action = vi.fn(
      async () => ({ ok: false, detail: 'Unknown type' }) as const,
    );
    const onClose = renderDialog(action);
    fireEvent.click(option(/Beta/));
    fireEvent.click(screen.getByRole('button', { name: 'Set' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Unknown type');
    expect(onClose).not.toHaveBeenCalled();
  });
});
