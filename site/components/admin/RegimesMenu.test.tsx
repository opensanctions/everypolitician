import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import RegimesMenu from '@/components/admin/RegimesMenu';
import { regimes } from '@/test/cadre';

vi.mock('next/navigation', () => ({
  usePathname: () => '/admin/regimes/FATF/',
}));

describe('RegimesMenu', () => {
  it('links each regime to its page and marks the current one', () => {
    render(<RegimesMenu regimes={regimes} />);
    const toggle = screen.getByRole('button', { name: 'Regimes' });
    expect(toggle).toHaveAttribute('aria-current', 'page');
    fireEvent.click(toggle);
    const eu = screen.getByRole('link', { name: /EU-AMLR/ });
    const fatf = screen.getByRole('link', { name: /FATF/ });
    expect(eu).toHaveAttribute(
      'href',
      expect.stringMatching(/^\/admin\/regimes\/EU-AMLR\/?$/),
    );
    expect(fatf).toHaveAttribute(
      'href',
      expect.stringMatching(/^\/admin\/regimes\/FATF\/?$/),
    );
    expect(fatf).toHaveClass('active');
    expect(eu).not.toHaveClass('active');
  });
});
