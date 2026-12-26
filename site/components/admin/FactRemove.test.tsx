import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import {
  deprecateFactAction,
  retireFactAction,
} from '@/app/(admin)/admin/facts/actions';
import FactRemove from '@/components/admin/FactRemove';
import { positionFacts } from '@/test/cadre';

vi.mock('@/app/(admin)/admin/facts/actions', () => ({
  deprecateFactAction: vi.fn(),
  retireFactAction: vi.fn(),
}));

const [live, , deprecated] = positionFacts.name;

describe('FactRemove', () => {
  it.each([
    [false, 'Deprecate', deprecateFactAction],
    [true, 'Retire', retireFactAction],
  ])(
    'deprecates another author’s value and retires one’s own (mine: %s)',
    async (mine, submit, action) => {
      vi.mocked(action).mockResolvedValue({ ok: true });
      render(
        <FactRemove
          resource="position"
          property="name"
          fact={live}
          author="wd-positions"
          mine={mine}
        />,
      );
      fireEvent.click(
        screen.getByRole('button', {
          name: 'Remove value: Member of the Bundestag',
        }),
      );
      expect(
        screen.getByRole('radio', { name: new RegExp(submit) }),
      ).toBeChecked();
      fireEvent.click(screen.getByRole('button', { name: submit }));
      await vi.waitFor(() => expect(action).toHaveBeenCalled());
      const form = vi.mocked(action).mock.calls[0][0];
      expect(Object.fromEntries(form)).toMatchObject({
        id: String(live.id),
        record: 'mysociety-ep/member-bundestag',
        property: 'name',
        value: 'Member of the Bundestag',
        lang: 'eng',
      });
    },
  );

  it('undoes a deprecation by retiring the deprecated row', async () => {
    vi.mocked(retireFactAction).mockReset().mockResolvedValue({ ok: true });
    render(
      <FactRemove
        resource="position"
        property="name"
        fact={deprecated}
        author={undefined}
        mine
      />,
    );
    fireEvent.click(
      screen.getByRole('button', { name: 'Undo deprecation: MdB' }),
    );
    expect(screen.queryByRole('radio')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Undo deprecation' }));
    await vi.waitFor(() => expect(retireFactAction).toHaveBeenCalled());
    const form = vi.mocked(retireFactAction).mock.calls[0][0];
    expect(form.get('id')).toBe(String(deprecated.id));
  });
});
