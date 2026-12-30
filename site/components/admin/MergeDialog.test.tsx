import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import MergeDialog from '@/components/admin/MergeDialog';

const replace = vi.fn();
vi.mock('next/navigation', () => ({ useRouter: () => ({ replace }) }));

function renderDialog(action: Parameters<typeof MergeDialog>[0]['action']) {
  render(
    <MergeDialog
      noun="people"
      kept={90417}
      gone={131558}
      action={action}
      closeHref="/admin/people/131558/similar/"
    >
      <p>comparison</p>
    </MergeDialog>,
  );
  fireEvent.click(screen.getByRole('button', { name: 'Merge into ep/90417' }));
}

describe('MergeDialog', () => {
  it('sends both ids and goes to the survivor', async () => {
    const action = vi
      .fn()
      .mockResolvedValue({ ok: true, href: '/admin/people/90417/' });
    renderDialog(action);
    await vi.waitFor(() =>
      expect(replace).toHaveBeenCalledWith('/admin/people/90417/'),
    );
    const form = action.mock.calls[0][0];
    expect(Object.fromEntries(form)).toMatchObject({
      kept: '90417',
      gone: '131558',
    });
  });

  it('shows cadre’s refusal and stays open', async () => {
    const detail = 'Person 131558 is restricted and is not merged';
    renderDialog(vi.fn().mockResolvedValue({ ok: false, detail }));
    expect(await screen.findByText(detail)).toBeInTheDocument();
    expect(screen.getByText('comparison')).toBeInTheDocument();
  });
});
