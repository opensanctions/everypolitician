import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import SecretActionDialog from '@/components/admin/SecretActionDialog';

describe('SecretActionDialog', () => {
  it('shows the secret the write made in place of the form', async () => {
    const action = vi.fn(async () => ({ ok: true, secret: 's3cret' }) as const);
    render(
      <SecretActionDialog
        title="Rotate secret"
        submit="Rotate"
        notePlaceholder="Why"
        action={action}
        secretTitle="Secret rotated"
        secretSubject="wd-persons"
        onClose={() => {}}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Rotate' }));
    expect(await screen.findByLabelText('Secret')).toHaveValue('s3cret');
    expect(screen.getByText('Secret rotated')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Rotate' })).toBeNull();
  });
});
