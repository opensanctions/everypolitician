import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import Combobox, { matchOptions } from '@/components/admin/Combobox';

const LANGS = [
  { value: 'deu', detail: 'German' },
  { value: 'gsw', detail: 'Swiss German' },
  { value: 'eng', detail: 'English' },
];

describe('Combobox', () => {
  it.each([
    ['', ['deu', 'gsw', 'eng']],
    ['DE', ['deu']],
    ['german', ['deu', 'gsw']],
    ['g', ['gsw', 'deu']],
    ['fra', []],
  ])('suggests for %j codes it prefixes, then details', (query, values) => {
    expect(matchOptions(LANGS, query).map((o) => o.value)).toEqual(values);
  });

  it('picks a suggestion with the keyboard and submits what is typed', () => {
    render(
      <form aria-label="facts">
        <Combobox name="lang" label="Lang" options={LANGS} />
      </form>,
    );
    const field = screen.getByRole('combobox', { name: 'Lang' });
    fireEvent.change(field, { target: { value: 'ger' } });
    fireEvent.keyDown(field, { key: 'ArrowDown' });
    expect(screen.getByRole('option', { selected: true })).toHaveTextContent(
      'gswSwiss German',
    );
    fireEvent.keyDown(field, { key: 'Enter' });
    expect(screen.queryByRole('listbox')).toBeNull();
    const form = screen.getByRole('form', { name: 'facts' }) as HTMLFormElement;
    expect(new FormData(form).get('lang')).toBe('gsw');
  });
});
