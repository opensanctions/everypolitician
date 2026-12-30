import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import RuleExposureTable from '@/components/admin/RuleExposureTable';
import { rule } from '@/test/cadre';

describe('RuleExposureTable', () => {
  it('lists the rules grouped by regime, with their periods after leaving office', () => {
    render(
      <RuleExposureTable
        rules={[
          rule('EU-1', null, [], { after_office_maximum: 1826 }),
          rule('EU-2', null, [], {
            after_office_minimum: 0,
            after_office_maximum: 0,
          }),
          rule('GB-1', null, [], {
            regime_code: 'GB-MLR',
            after_office_minimum: null,
          }),
        ]}
      />,
    );
    const [eu1, eu2, gb] = screen.getAllByRole('row').slice(1);
    expect(within(eu1).getByRole('link', { name: 'EU-AMLR' })).toHaveAttribute(
      'href',
      expect.stringMatching(/^\/admin\/regimes\/EU-AMLR\/?$/),
    );
    expect(within(eu1).getByRole('link', { name: 'EU-1' })).toHaveAttribute(
      'href',
      expect.stringMatching(/^\/admin\/regimes\/EU-AMLR\/?#EU-1$/),
    );
    expect(eu1).toHaveTextContent(
      'leaving office + 1 yearleaving office + 5 years',
    );
    expect(within(eu2).queryByRole('link', { name: 'EU-AMLR' })).toBeNull();
    expect(eu2).toHaveTextContent('leaving office—');
    expect(within(gb).getByRole('link', { name: 'GB-MLR' })).toBeVisible();
    expect(gb).toHaveTextContent('no time limit—');
  });
});
