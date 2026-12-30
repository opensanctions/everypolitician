import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react';
import { refresh } from 'next/cache';
import { afterEach, describe, expect, it, vi } from 'vitest';

import type { Term } from '@/lib/cadre/types';
import { jsonResponse } from '@/test/opensanctions';
import { addFetchHandler, mockFetch } from '@/vitest.setup';
import BodyTermsPage from './page';

vi.mock('next/headers', () => ({
  headers: async () => new Headers({ 'x-goog-iap-jwt-assertion': 'test' }),
}));
vi.mock('next/cache', () => ({ refresh: vi.fn() }));

const term: Term = {
  id: 8,
  body_id: 3,
  label: '19th Bundestag',
  start_date: '2017-10',
  end_date: '2021',
  source_url: 'https://www.bundestag.de/calendar',
  created_at: '2026-01-01T00:00:00Z',
};

async function show(terms: Term[], editor = true, offset = 0) {
  addFetchHandler((url, init) => {
    if (init?.method && init.method !== 'GET') return null;
    switch (new URL(url).pathname) {
      case '/api/1/bodies/3':
        return jsonResponse({ id: 3 });
      case '/api/1/me':
        return jsonResponse({
          roles: editor ? ['data-viewer', 'data-editor'] : ['data-viewer'],
        });
      case '/api/1/bodies/3/terms':
        return jsonResponse(terms);
      default:
        return null;
    }
  });
  render(
    await BodyTermsPage({
      params: Promise.resolve({ id: '3' }),
      searchParams: Promise.resolve({ offset: String(offset) }),
    }),
  );
}

function button(name: string) {
  return screen.getByRole('button', { name });
}

afterEach(() => vi.mocked(refresh).mockClear());

describe('Body terms', () => {
  it('distinguishes an unavailable calendar from an empty one', async () => {
    addFetchHandler((url) =>
      url.endsWith('/terms')
        ? jsonResponse({ detail: 'Internal server error', errors: [] }, 500)
        : null,
    );
    await show([]);
    expect(
      screen.getByText('Cadre could not load the term calendar.'),
    ).toBeInTheDocument();
    expect(screen.queryByText('No terms recorded.')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Add term' })).toBeNull();
  });

  it('shows dates as given and links to the source without offering edits to viewers', async () => {
    await show(
      [
        term,
        {
          ...term,
          id: 7,
          label: null,
          source_url: null,
          start_date: '2013',
          end_date: '2017-10-24',
        },
      ],
      false,
    );
    expect(screen.getByText('19th Bundestag')).toBeInTheDocument();
    expect(screen.getByText('2017-10')).toBeInTheDocument();
    expect(screen.getByText('2017-10-24')).toBeInTheDocument();
    expect(screen.getAllByText('none')).toHaveLength(2);
    expect(screen.getByRole('link', { name: 'bundestag.de' })).toHaveAttribute(
      'href',
      term.source_url,
    );
    expect(screen.queryByRole('button', { name: /term/i })).toBeNull();
  });

  it('pages locally and keeps the previous page visible after the last row is removed', async () => {
    const terms = Array.from({ length: 20 }, (_, i) => ({
      ...term,
      id: i,
      label: String(i),
    }));
    await show(terms, false, 20);
    expect(screen.getByText('1–20 of 20')).toBeInTheDocument();
    expect(screen.getAllByRole('row')).toHaveLength(21);
  });

  it('keeps entered dates after a conflict and refreshes the empty calendar on success', async () => {
    await show([]);
    expect(screen.getByText('No terms recorded.')).toBeInTheDocument();
    let conflict = true;
    addFetchHandler(() =>
      conflict
        ? jsonResponse(
            { detail: 'Start date conflicts with 19th Bundestag', errors: [] },
            409,
          )
        : jsonResponse(term, 201),
    );
    fireEvent.click(button('Add term'));
    const dialog = within(screen.getByRole('dialog'));
    const start = dialog.getByLabelText('Start date');
    const end = dialog.getByLabelText('End date');
    expect(start).toBeRequired();
    expect(end).toBeRequired();
    fireEvent.change(start, { target: { value: '2017-10' } });
    fireEvent.change(end, { target: { value: '2021' } });
    fireEvent.change(dialog.getByLabelText(/Note/), {
      target: { value: 'Official calendar' },
    });
    fireEvent.click(dialog.getByRole('button', { name: 'Add term' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Start date conflicts with 19th Bundestag',
    );
    expect(start).toHaveValue('2017-10');
    expect(refresh).not.toHaveBeenCalled();
    await waitFor(() =>
      expect(dialog.getByRole('button', { name: 'Add term' })).toBeEnabled(),
    );
    conflict = false;
    fireEvent.change(start, { target: { value: '2017-11' } });
    fireEvent.click(dialog.getByRole('button', { name: 'Add term' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    const [url, init] = mockFetch.mock.calls.at(-1)!;
    expect(new URL(String(url)).pathname).toBe('/api/1/bodies/3/terms');
    expect(init?.method).toBe('POST');
    expect(JSON.parse(String(init?.body))).toEqual({
      start_date: '2017-11',
      end_date: '2021',
      label: null,
      source_url: null,
      audit: { note: 'Official calendar' },
    });
    expect(refresh).toHaveBeenCalledOnce();
  });

  it('deletes only the confirmed term with an audit note', async () => {
    await show([term]);
    addFetchHandler(async () => new Response(null, { status: 204 }));
    const remove = button('Delete term starting 2017-10');
    fireEvent.click(remove);
    expect(screen.getByRole('dialog')).toHaveTextContent('19th Bundestag');
    fireEvent.click(button('Cancel'));
    expect(
      mockFetch.mock.calls.some(([, init]) => init?.method === 'DELETE'),
    ).toBe(false);
    fireEvent.click(remove);
    fireEvent.change(screen.getByLabelText(/Note/), {
      target: { value: 'Correction' },
    });
    fireEvent.click(button('Delete term'));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    const [url, init] = mockFetch.mock.calls.at(-1)!;
    expect(String(url)).toMatch(
      /\/api\/1\/bodies\/3\/terms\/8\?note=Correction$/,
    );
    expect(init?.method).toBe('DELETE');
    expect(refresh).toHaveBeenCalledOnce();
  });
});
