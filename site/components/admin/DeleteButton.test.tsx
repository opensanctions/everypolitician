import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import DeleteButton from '@/components/admin/DeleteButton';

const replace = vi.fn();
vi.mock('next/navigation', () => ({ useRouter: () => ({ replace }) }));

describe('DeleteButton', () => {
  it('sends the id and note once confirmed, and goes to the list the action names', async () => {
    const action = vi
      .fn()
      .mockResolvedValue({ ok: true, href: '/admin/bodies/' });
    render(<DeleteButton noun="body" id={42} action={action} />);
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
    fireEvent.change(screen.getByLabelText(/Note/), {
      target: { value: 'duplicate' },
    });
    const dialog = screen.getByRole('dialog');
    fireEvent.click(
      Array.from(dialog.querySelectorAll('button')).find(
        (b) => b.textContent === 'Delete',
      )!,
    );
    await vi.waitFor(() =>
      expect(replace).toHaveBeenCalledWith('/admin/bodies/'),
    );
    expect(Object.fromEntries(action.mock.calls[0][0])).toMatchObject({
      id: '42',
      note: 'duplicate',
    });
  });
});
