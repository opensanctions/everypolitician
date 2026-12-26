import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { decidePersonAction } from '@/app/(admin)/admin/people/[id]/actions';
import PersonRemove from '@/components/admin/PersonRemove';

vi.mock('@/app/(admin)/admin/people/[id]/actions', () => ({
  decidePersonAction: vi.fn(),
}));

describe('PersonRemove', () => {
  it.each([
    ['active', ['Restrict', 'Suppress']],
    ['pending', ['Restrict', 'Suppress']],
    ['removed', ['Restrict', 'Suppress']],
    ['restricted', ['Release', 'Suppress']],
    ['suppressed', ['Release']],
  ] as const)(
    'offers the decisions cadre accepts for a %s person, the first chosen',
    (status, offered) => {
      render(<PersonRemove id={7} name="Ada Example" status={status} />);
      fireEvent.click(screen.getByRole('button', { name: 'Remove…' }));
      const radios = screen.getAllByRole<HTMLInputElement>('radio');
      expect(
        radios.map((r) => r.labels?.[0].querySelector('strong')?.textContent),
      ).toEqual([...offered]);
      expect(radios[0]).toBeChecked();
      expect(
        screen.getByRole('button', { name: `${offered[0]} person` }),
      ).toBeInTheDocument();
    },
  );

  it('sends the chosen decision with the person’s id and the note', async () => {
    vi.mocked(decidePersonAction).mockResolvedValue({ ok: true });
    render(<PersonRemove id={7} name="Ada Example" status="active" />);
    fireEvent.click(screen.getByRole('button', { name: 'Remove…' }));
    fireEvent.click(screen.getByRole('radio', { name: /^Suppress/ }));
    fireEvent.change(screen.getByLabelText(/Note/), {
      target: { value: 'case 12' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Suppress person' }));
    await vi.waitFor(() => expect(decidePersonAction).toHaveBeenCalled());
    const form = vi.mocked(decidePersonAction).mock.calls[0][0];
    expect(Object.fromEntries(form)).toMatchObject({
      id: '7',
      decision: 'suppress',
      note: 'case 12',
    });
  });
});
