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
          event(2, {}),
        ]}
      />,
    );
    const [noted, bare] = screen.getAllByRole('listitem');
    expect(noted).toHaveTextContent('#4');
    expect(noted).toHaveTextContent('Fix the parent');
    expect(noted).toHaveTextContent('"population": 12');
    expect(bare).not.toHaveTextContent('Show request');
  });

  it('says when there is no history', () => {
    render(<HistoryLog events={[]} />);
    expect(screen.getByText('No history.')).toBeInTheDocument();
  });
});
