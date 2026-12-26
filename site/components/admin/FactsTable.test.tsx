import { fireEvent, render, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import FactsTable from '@/components/admin/FactsTable';
import { positionFacts } from '@/test/cadre';

const AUTHORS = { 3: 'wd-positions' };
const VALUES = {
  types: {},
  labels: { name: 'Name' },
  languages: { deu: 'German' },
  territories: {},
};

vi.mock('@/app/(admin)/admin/facts/actions', () => ({
  deprecateFactAction: vi.fn(),
  retireFactAction: vi.fn(),
}));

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
  it('lists each value once, named by its property on the first of its group, with what it was sent as or derived from', () => {
    render(
      <FactsTable facts={positionFacts} authors={AUTHORS} values={VALUES} />,
    );
    expect(cells().map((row) => row.slice(0, 4))).toEqual([
      ['name', 'Member of the Bundestag', 'eng', 'authority'],
      [
        '',
        'Mitglied des Deutschen Bundestagesverbatim: Mitglied des  Deutschen Bundestages ',
        'deu',
        'unsourced',
      ],
      ['', 'MdB', '', 'deprecated'],
      ['country', 'dederived from: territory:190', '', 'derived'],
    ]);
  });

  it.each([
    ['name', 'Name'],
    ['deu', 'German'],
  ])(
    'gives the label of a property or lang code on hover (%s)',
    async (code, label) => {
      render(
        <FactsTable facts={positionFacts} authors={AUTHORS} values={VALUES} />,
      );
      fireEvent.mouseOver(screen.getByText(code));
      expect(await screen.findByRole('tooltip')).toHaveTextContent(label);
    },
  );

  it('links a source by its host, then gives the record and names the author', () => {
    render(
      <FactsTable facts={positionFacts} authors={AUTHORS} values={VALUES} />,
    );
    const link = screen.getByRole('link', { name: 'bundestag.de' });
    expect(link).toHaveAttribute(
      'href',
      'https://www.bundestag.de/abgeordnete',
    );
    expect(cells()[0].slice(5, 7)).toEqual([
      'mysociety-ep/member-bundestag',
      'wd-positions',
    ]);
  });

  it('lets an editor remove every value but a derived one', () => {
    render(
      <FactsTable
        facts={positionFacts}
        authors={AUTHORS}
        values={VALUES}
        edit={{ resource: 'position', me: 1 }}
      />,
    );
    expect(
      screen
        .getAllByRole('button')
        .map((button) => button.getAttribute('aria-label')),
    ).toEqual([
      'Remove value: Member of the Bundestag',
      'Remove value: Mitglied des Deutschen Bundestages',
      'Undo deprecation: MdB',
    ]);
  });

  it('says when a resource has no facts', () => {
    render(
      <FactsTable facts={{ alias: [] }} authors={AUTHORS} values={VALUES} />,
    );
    expect(screen.queryByRole('table')).toBeNull();
    expect(screen.getByText('No facts.')).toBeInTheDocument();
  });
});
