import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import Num from '@/components/admin/Num';
import PersonLink from '@/components/admin/PersonLink';
import Stamp from '@/components/admin/Stamp';
import StatusText from '@/components/admin/StatusText';
import TerritoryLink from '@/components/admin/TerritoryLink';

describe('value parts', () => {
  it('groups the thousands of a number', () => {
    render(<Num value={83445000} />);
    expect(screen.getByText('83,445,000')).toBeInTheDocument();
  });

  it.each([
    ['active', true],
    ['current', true],
    ['dissolved', false],
    ['lapsed', false],
    ['ended', false],
    ['enabled', true],
    ['disabled', false],
  ] as const)('mutes the status %s only when healthy', (status, muted) => {
    render(<StatusText status={status} />);
    expect(screen.getByText(status).className !== '').toBe(muted);
  });

  it.each<[number | null, string | undefined, string]>([
    [1500, undefined, '1,500'],
    [null, undefined, 'unknown'],
    [null, 'none', 'none'],
  ])('shows %s as %s', (value, missing, text) => {
    render(<Num value={value} missing={missing} />);
    expect(screen.getByText(text)).toBeInTheDocument();
  });

  it('shows a stamp’s day, with the minute on hover and the machine-readable time', () => {
    const { container } = render(<Stamp at="2026-12-07T03:00:00Z" />);
    const time = container.querySelector('time');
    expect(time).toHaveAttribute('datetime', '2026-12-07T03:00:00Z');
    expect(time).toHaveAttribute('title', '2026-12-07 03:00');
    expect(time).toHaveTextContent(/^2026-12-07$/);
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
});
