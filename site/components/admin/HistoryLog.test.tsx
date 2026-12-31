import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import HistoryLog from '@/components/admin/HistoryLog';
import type { EventRead } from '@/lib/cadre/types';

function event(id: number, change: Partial<EventRead>): EventRead {
  return {
    id,
    account_id: 4,
    action: 'PATCH /territories/r/{namespace}/{key}',
    note: null,
    body: null,
    moved: [],
    repointed: [],
    resources: [],
    created_at: '2026-12-07T03:00:00Z',
    ...change,
  };
}

describe('HistoryLog', () => {
  it('shows each event with its note and request when it has them', () => {
    render(
      <HistoryLog
        events={[
          event(1, { note: 'Fix the parent', body: { population: 12 } }),
          event(2, { account_id: 9 }),
        ]}
        accounts={{ 4: 'territory_base' }}
      />,
    );
    const [noted, bare] = screen.getAllByRole('listitem');
    expect(noted).toHaveTextContent('territory_base');
    expect(noted).toHaveTextContent('Fix the parent');
    expect(noted).toHaveTextContent('"population": 12');
    expect(bare).toHaveTextContent('#9');
    expect(bare).not.toHaveTextContent('Show request');
  });

  it('says when there is no history', () => {
    render(<HistoryLog events={[]} accounts={{}} />);
    expect(screen.getByText('No history.')).toBeInTheDocument();
  });
});
