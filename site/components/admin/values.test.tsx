import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import ExposureState from '@/components/admin/ExposureState';
import FactValue from '@/components/admin/FactValue';
import Num from '@/components/admin/Num';
import PersonLink from '@/components/admin/PersonLink';
import Stamp from '@/components/admin/Stamp';
import StatusText from '@/components/admin/StatusText';
import TerritoryLink from '@/components/admin/TerritoryLink';
import type { TerritoryDetail } from '@/lib/cadre/types';

describe('value parts', () => {
  it('groups the thousands of a number', () => {
    render(<Num value={83445000} />);
    expect(screen.getByText('83,445,000')).toBeInTheDocument();
  });

  it.each([
    ['active', true],
    ['current', true],
    ['dissolved', false],
    ['ended', false],
    ['enabled', true],
    ['disabled', false],
  ] as const)('mutes the status %s only when healthy', (status, muted) => {
    render(<StatusText status={status} />);
    expect(screen.getByText(status).className !== '').toBe(muted);
  });

  it.each([
    ['pending', 'bg-info-subtle'],
    ['removed', 'bg-light'],
    ['restricted', 'bg-warning-subtle'],
    ['suppressed', 'bg-danger-subtle'],
  ] as const)('pills a %s person in its colour', (status, fill) => {
    render(<StatusText status={status} />);
    expect(screen.getByText(status)).toHaveClass('badge', fill);
  });

  it.each([
    ['exposed', 'text-info'],
    ['former', 'text-info'],
    ['lapsed', 'text-body-tertiary'],
  ] as const)(
    'shows the exposure state %s as its word, with its meaning on hover',
    async (state, colour) => {
      render(<ExposureState state={state} />);
      const word = screen.getByText(state);
      expect(word).toHaveClass(colour);
      fireEvent.mouseOver(word);
      expect(await screen.findByRole('tooltip')).toHaveTextContent(
        `${state}: `,
      );
    },
  );

  it.each<[number | null, string | undefined, string]>([
    [1500, undefined, '1,500'],
    [null, undefined, 'unknown'],
    [null, 'none', 'none'],
  ])('shows %s as %s', (value, missing, text) => {
    render(<Num value={value} missing={missing} />);
    expect(screen.getByText(text)).toBeInTheDocument();
  });

  it('shows a stamp’s day, with the minute on hover and the machine-readable time', async () => {
    const { container } = render(<Stamp at="2026-12-07T03:00:00Z" />);
    const time = container.querySelector('time')!;
    expect(time).toHaveAttribute('datetime', '2026-12-07T03:00:00Z');
    expect(time).toHaveTextContent(/^2026-12-07$/);
    fireEvent.mouseOver(time);
    expect(await screen.findByRole('tooltip')).toHaveTextContent(
      '2026-12-07 03:00',
    );
  });

  it('links a territory to its page', () => {
    render(<TerritoryLink territory={{ id: 4, code: 'ae', label: 'UAE' }} />);
    expect(screen.getByRole('link', { name: /UAE/ })).toHaveAttribute(
      'href',
      expect.stringMatching(/^\/admin\/territories\/4\/?$/),
    );
  });

  it.each<[string | null, RegExp]>([
    ['Angela Merkel', /^Angela Merkel$/],
    [null, /no label #88/],
  ])('links a person labelled %s to their page', (label, name) => {
    render(<PersonLink person={{ id: 88, label }} />);
    expect(screen.getByRole('link', { name })).toHaveAttribute(
      'href',
      expect.stringMatching(/^\/admin\/people\/88\/?$/),
    );
  });

  it.each([
    [
      'url',
      'https://www.bundestag.de/abgeordnete',
      'link',
      'bundestag.de/abgeordnete',
    ],
    ['country', 'de', 'link', 'deGermany'],
    ['country', 'ddr', 'text', 'ddr'],
    ['name', 'MdB', 'text', 'MdB'],
  ])('shows a %s fact %s as %s', async (type, value, kind, text) => {
    const germany = {
      id: 190,
      code: 'de',
      label: 'Germany',
    } as TerritoryDetail;
    const { container } = render(
      <FactValue value={value} type={type} territories={{ de: germany }} />,
    );
    expect(container).toHaveTextContent(text);
    const link = container.querySelector('a');
    if (kind === 'text') return expect(link).toBeNull();
    if (type === 'url') {
      expect(link).toHaveAttribute('href', value);
      expect(link).toHaveAttribute('target', '_blank');
      fireEvent.mouseOver(link!);
      expect(await screen.findByRole('tooltip')).toHaveTextContent(value);
    } else {
      expect(link).toHaveAttribute(
        'href',
        expect.stringMatching(/^\/admin\/territories\/190\/?$/),
      );
    }
  });
});
