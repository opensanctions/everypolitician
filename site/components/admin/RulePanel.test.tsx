import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import RulePanel from '@/components/admin/RulePanel';
import { rules, typeLabels } from '@/test/cadre';

describe('RulePanel', () => {
  it('lists the position types a rule links with their labels and notes', () => {
    render(<RulePanel rule={rules[0]} typeLabels={typeLabels} />);
    const rows = screen.getAllByRole('row').slice(1);
    expect(rows.map((row) => row.textContent)).toEqual([
      'government.ministerMinisterdeputy ministers too',
      'head_of_stateHead of state',
    ]);
    expect(
      screen.getByRole('link', { name: 'government.minister' }),
    ).toHaveAttribute(
      'href',
      expect.stringMatching(
        /^\/admin\/positions\/?\?type=government\.minister$/,
      ),
    );
  });

  it('says when a rule links no position types', () => {
    render(<RulePanel rule={rules[1]} typeLabels={typeLabels} />);
    expect(screen.queryByRole('table')).toBeNull();
    expect(screen.getByText('No position types linked.')).toBeInTheDocument();
  });

  it('shows a quote an earlier rule already shows as a link to that rule', () => {
    render(
      <RulePanel
        rule={rules[1]}
        sameAs="EU-AMLR-EXECUTIVE"
        typeLabels={typeLabels}
      />,
    );
    const panel = screen.getByRole('region');
    expect(within(panel).queryByText(/heads of State/)).toBeNull();
    expect(
      within(panel).getByRole('link', { name: 'EU-AMLR-EXECUTIVE' }),
    ).toHaveAttribute('href', '#EU-AMLR-EXECUTIVE');
  });
});
