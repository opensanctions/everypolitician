import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react';
import { refresh } from 'next/cache';
import { afterEach, describe, expect, it, vi } from 'vitest';

import type { PositionPage } from '@/lib/cadre/types';
import { jsonResponse } from '@/test/opensanctions';
import { addFetchHandler, mockFetch } from '@/vitest.setup';
import PositionPagesPage from './page';

vi.mock('next/headers', () => ({
  headers: async () => new Headers({ 'x-goog-iap-jwt-assertion': 'test' }),
}));
vi.mock('next/cache', () => ({ refresh: vi.fn() }));

const page: PositionPage = {
  id: 8,
  position_id: 3,
  url: 'https://de.wikipedia.org/wiki/Bundeskanzler',
  status: 'candidate',
  method: 'wikipedia reference',
  read_at: null,
  author: 1,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
};

async function show(pages: PositionPage[], editor = true) {
  addFetchHandler((url, init) => {
    if (init?.method && init.method !== 'GET') return null;
    switch (new URL(url).pathname) {
      case '/api/1/positions/3':
        return jsonResponse({ id: 3 });
      case '/api/1/me':
        return jsonResponse({
          roles: editor ? ['data-viewer', 'data-editor'] : ['data-viewer'],
        });
      case '/api/1/positions/3/pages':
        return jsonResponse(pages);
      default:
        return null;
    }
  });
  render(
    await PositionPagesPage({
      params: Promise.resolve({ id: '3' }),
      searchParams: Promise.resolve({}),
    }),
  );
}

function lastWrite(method: string, path: string) {
  const [url, init] = mockFetch.mock.calls.at(-1)!;
  expect(new URL(String(url)).pathname).toBe(`/api/1/positions/3/${path}`);
  expect(init?.method).toBe(method);
  return JSON.parse(String(init?.body));
}

afterEach(() => vi.mocked(refresh).mockClear());

describe('Position pages', () => {
  it('lists pages with their status without offering edits to viewers', async () => {
    await show(
      [
        page,
        {
          ...page,
          id: 9,
          url: 'https://old.example',
          status: 'rejected',
          method: null,
        },
      ],
      false,
    );
    expect(
      screen.getByRole('link', { name: 'de.wikipedia.org/wiki/Bundeskanzler' }),
    ).toHaveAttribute('href', page.url);
    expect(screen.getByText('rejected')).toBeInTheDocument();
    expect(screen.getByText('wikipedia reference')).toBeInTheDocument();
    expect(screen.queryByRole('button')).toBeNull();
  });

  it('adds a URL with how it was found and refreshes', async () => {
    await show([]);
    expect(screen.getByText('No pages recorded.')).toBeInTheDocument();
    addFetchHandler(() => jsonResponse(page, 201));
    fireEvent.click(screen.getByRole('button', { name: 'Add URL' }));
    const dialog = within(screen.getByRole('dialog'));
    const url = dialog.getByLabelText('URL');
    expect(url).toBeRequired();
    fireEvent.change(url, { target: { value: page.url } });
    fireEvent.change(dialog.getByLabelText(/Method/), {
      target: { value: 'manual browse' },
    });
    fireEvent.change(dialog.getByLabelText(/Note/), {
      target: { value: 'Official title' },
    });
    fireEvent.click(dialog.getByRole('button', { name: 'Add URL' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(lastWrite('POST', 'pages')).toEqual({
      url: page.url,
      method: 'manual browse',
      audit: { note: 'Official title' },
    });
    expect(refresh).toHaveBeenCalledOnce();
  });

  it('rejects only pages not yet rejected, keeping the row', async () => {
    await show([
      page,
      { ...page, id: 9, url: 'https://old.example', status: 'rejected' },
    ]);
    expect(
      screen.queryByRole('button', { name: 'Reject https://old.example' }),
    ).toBeNull();
    addFetchHandler(() => jsonResponse({ ...page, status: 'rejected' }));
    fireEvent.click(screen.getByRole('button', { name: `Reject ${page.url}` }));
    fireEvent.change(screen.getByLabelText(/Note/), {
      target: { value: 'About the office, not this term' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Reject page' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(lastWrite('PATCH', 'pages/8')).toEqual({
      status: 'rejected',
      audit: { note: 'About the office, not this term' },
    });
    expect(refresh).toHaveBeenCalledOnce();
  });

  it('edits the URL, method and status and keeps the form after a conflict', async () => {
    await show([page]);
    let conflict = true;
    addFetchHandler(() =>
      conflict
        ? jsonResponse(
            {
              detail: 'The position already has the page https://b.example',
              errors: [],
            },
            409,
          )
        : jsonResponse(page),
    );
    fireEvent.click(screen.getByRole('button', { name: `Edit ${page.url}` }));
    const dialog = within(screen.getByRole('dialog'));
    const url = dialog.getByLabelText('URL');
    expect(url).toHaveValue(page.url);
    expect(dialog.getByLabelText(/Method/)).toHaveValue('wikipedia reference');
    expect(dialog.getByLabelText('Status')).toHaveValue('candidate');
    fireEvent.change(url, { target: { value: 'https://b.example' } });
    fireEvent.change(dialog.getByLabelText(/Method/), {
      target: { value: '' },
    });
    fireEvent.change(dialog.getByLabelText('Status'), {
      target: { value: 'attached' },
    });
    fireEvent.click(dialog.getByRole('button', { name: 'Save page' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The position already has the page https://b.example',
    );
    expect(url).toHaveValue('https://b.example');
    expect(refresh).not.toHaveBeenCalled();
    await waitFor(() =>
      expect(dialog.getByRole('button', { name: 'Save page' })).toBeEnabled(),
    );
    conflict = false;
    fireEvent.change(url, { target: { value: 'https://c.example' } });
    fireEvent.click(dialog.getByRole('button', { name: 'Save page' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(lastWrite('PATCH', 'pages/8')).toEqual({
      url: 'https://c.example',
      method: null,
      status: 'attached',
    });
    expect(refresh).toHaveBeenCalledOnce();
  });
});
