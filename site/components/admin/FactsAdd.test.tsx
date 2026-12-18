import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { writeFactsAction } from '@/app/(admin)/admin/facts/actions';
import FactsAdd from '@/components/admin/FactsAdd';

vi.mock('@/app/(admin)/admin/facts/actions', () => ({
  writeFactsAction: vi.fn(),
}));

const RECORDS = [
  { namespace: 'mysociety-ep', key: 'member-bundestag' },
  { namespace: 'ep', key: '1204' },
];

function open() {
  render(
    <FactsAdd
      resource="position"
      subject="Member of the Bundestag"
      records={RECORDS}
      properties={[
        {
          name: 'wikidataId',
          label: 'Wikidata ID',
          type: 'identifier',
          format: 'wikidata',
        },
        { name: 'alias', label: 'Other name', type: 'name', format: null },
      ]}
      languages={[{ code: 'deu', label: 'German' }]}
    />,
  );
  fireEvent.click(screen.getByRole('button', { name: 'Add facts…' }));
}

describe('FactsAdd', () => {
  it('writes to cadre’s own record unless another is chosen', () => {
    open();
    expect(screen.getByLabelText('Record')).toHaveValue('ep/1204');
  });

  it('suggests properties by name and type, the format for identifiers', () => {
    open();
    fireEvent.focus(screen.getByRole('combobox', { name: 'Property 1' }));
    expect(
      within(screen.getByRole('listbox'))
        .getAllByRole('option')
        .map((option) => option.textContent),
    ).toEqual(['wikidataIdwikidata', 'aliasname']);
  });

  it('takes typing in field order, adding a row when Tab leaves a filled last one', async () => {
    open();
    await waitFor(() =>
      expect(screen.getByLabelText('Source URL')).toHaveFocus(),
    );
    expect(
      screen.getByRole('button', { name: 'Remove row 1' }),
    ).toHaveAttribute('tabindex', '-1');
    const lang = screen.getByRole('combobox', { name: 'Lang 1' });
    fireEvent.keyDown(lang, { key: 'Tab' });
    expect(screen.queryByRole('combobox', { name: 'Property 2' })).toBeNull();
    fireEvent.change(screen.getByLabelText('Value 1'), {
      target: { value: 'MdB' },
    });
    fireEvent.keyDown(lang, { key: 'Tab', shiftKey: true });
    expect(screen.queryByRole('combobox', { name: 'Property 2' })).toBeNull();
    fireEvent.keyDown(lang, { key: 'Tab' });
    expect(screen.getByRole('combobox', { name: 'Property 2' })).toHaveFocus();
  });

  it('sends every row, counted in its button, with the shared fields', async () => {
    vi.mocked(writeFactsAction).mockResolvedValue({ ok: true });
    open();
    fireEvent.click(screen.getByRole('button', { name: 'Add row' }));
    fireEvent.click(screen.getByRole('button', { name: 'Add row' }));
    fireEvent.click(screen.getByRole('button', { name: 'Remove row 2' }));
    fireEvent.change(screen.getByRole('combobox', { name: 'Property 2' }), {
      target: { value: 'alias' },
    });
    fireEvent.change(screen.getByLabelText('Value 2'), {
      target: { value: 'MdB' },
    });
    fireEvent.change(screen.getByLabelText('Source URL'), {
      target: { value: 'https://www.bundestag.de/' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Add 2 facts' }));
    await vi.waitFor(() => expect(writeFactsAction).toHaveBeenCalled());
    const form = vi.mocked(writeFactsAction).mock.calls[0][0];
    expect(form.getAll('property')).toEqual(['', 'alias']);
    expect(form.getAll('value')).toEqual(['', 'MdB']);
    expect(form.get('source_url')).toBe('https://www.bundestag.de/');
    expect(form.get('rank')).toBe('research');
    expect(form.get('resource')).toBe('position');
  });
});
