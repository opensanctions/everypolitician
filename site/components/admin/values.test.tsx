import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import Num from '@/components/admin/Num';
import Population from '@/components/admin/Population';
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
    ['dissolved', false],
  ] as const)('mutes the status %s only when active', (status, muted) => {
    render(<StatusText status={status} />);
    expect(screen.getByText(status).className !== '').toBe(muted);
  });

  it.each<[number | null, string]>([
    [1500, '1,500'],
    [null, 'unknown'],
  ])('shows the population %s as %s', (value, text) => {
    render(<Population value={value} />);
    expect(screen.getByText(text)).toBeInTheDocument();
  });

  it('marks a stamp with its machine-readable time', () => {
    const { container } = render(<Stamp at="2026-12-07T03:00:00Z" />);
    const time = container.querySelector('time');
    expect(time).toHaveAttribute('datetime', '2026-12-07T03:00:00Z');
    expect(time).toHaveTextContent('2026-12-07 03:00');
  });

  it('links a territory to its page', () => {
    render(<TerritoryLink territory={{ id: 4, code: 'ae', label: 'UAE' }} />);
    expect(screen.getByRole('link', { name: /UAE/ })).toHaveAttribute(
      'href',
      expect.stringMatching(/^\/admin\/territories\/4\/?$/),
    );
  });
});
