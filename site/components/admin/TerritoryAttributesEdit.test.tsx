import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { writeTerritoryAction } from '@/app/(admin)/admin/territories/[id]/actions';
import TerritoryAttributesEdit from '@/components/admin/TerritoryAttributesEdit';

vi.mock('@/app/(admin)/admin/territories/[id]/actions', () => ({
  writeTerritoryAction: vi.fn(),
}));

const BAVARIA = {
  id: 7,
  code: 'de-by',
  level: 'regional',
  status: 'active',
} as const;

describe('TerritoryAttributesEdit', () => {
  it('opens one dialog for all three fields, focused on the clicked one', async () => {
    render(<TerritoryAttributesEdit territory={BAVARIA} focus="status" />);
    fireEvent.click(screen.getByRole('button', { name: 'Change status' }));
    expect(screen.getByLabelText('Code')).toHaveValue('de-by');
    expect(screen.getByLabelText('Level')).toHaveValue('regional');
    await waitFor(() => expect(screen.getByLabelText('Status')).toHaveFocus());
  });

  it('sends every field with the note and shows cadre’s refusal', async () => {
    vi.mocked(writeTerritoryAction).mockResolvedValue({
      ok: false,
      detail: 'A regional territory cannot sit below municipal territory 3',
    });
    render(<TerritoryAttributesEdit territory={BAVARIA} focus="code" />);
    fireEvent.click(screen.getByRole('button', { name: 'Change code' }));
    fireEvent.change(screen.getByLabelText('Code'), { target: { value: '' } });
    fireEvent.change(screen.getByLabelText('Status'), {
      target: { value: 'dissolved' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(
      await screen.findByText(/cannot sit below municipal territory/),
    ).toBeVisible();
    const form = vi.mocked(writeTerritoryAction).mock.calls[0][0];
    expect(Object.fromEntries(form)).toMatchObject({
      id: '7',
      code: '',
      level: 'regional',
      status: 'dissolved',
    });
  });
});
