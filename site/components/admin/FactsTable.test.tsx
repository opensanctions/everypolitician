import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import FactsTable from '@/components/admin/FactsTable';
import { positionFacts } from '@/test/cadre';

function cells(): string[][] {
  return screen
    .getAllByRole('row')
    .slice(1)
    .map((row) =>
      within(row)
        .getAllByRole('cell')
        .map((cell) => cell.textContent!),
    );
}

describe('FactsTable', () => {
  it('lists each value once, named by its property on the first of its group', () => {
    render(<FactsTable facts={positionFacts} />);
    expect(cells().map((row) => row.slice(0, 4))).toEqual([
      ['name', 'Member of the Bundestag', 'eng', 'authority'],
      [
        '',
        'Mitglied des Deutschen Bundestagessent as Mitglied des  Deutschen Bundestages ',
        'deu',
        'unsourced',
      ],
      ['', 'MdB', '', 'deprecated'],
      ['country', 'de', '', 'derived'],
    ]);
  });

  it('links a source by its host and names the author by account id', () => {
    render(<FactsTable facts={positionFacts} />);
    const link = screen.getByRole('link', { name: 'bundestag.de' });
    expect(link).toHaveAttribute(
      'href',
      'https://www.bundestag.de/abgeordnete',
    );
    expect(cells()[0][5]).toBe('#3');
  });

  it('says when a resource has no facts', () => {
    render(<FactsTable facts={{ alias: [] }} />);
    expect(screen.queryByRole('table')).toBeNull();
    expect(screen.getByText('No facts.')).toBeInTheDocument();
  });
});
