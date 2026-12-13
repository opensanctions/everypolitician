'use client';

import { useRef, useState } from 'react';

const DEBOUNCE_MS = 200;

/**
 * Search cadre as the user types, for a picker whose options are too many to send.
 *
 * Returns the query, its setter, the hits shown for it and whether a search is
 * still running. While one runs the previous hits stay on screen, and an answer to
 * an older query, arriving late, never replaces a newer one.
 */
export function useSearch<T>(search: (q: string) => Promise<T[]>): {
  query: string;
  setQuery: (next: string) => void;
  hits: T[];
  searching: boolean;
} {
  const [query, setQuery] = useState('');
  const [found, setFound] = useState<{ q: string; hits: T[] }>();
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const latest = useRef('');

  const update = (next: string) => {
    setQuery(next);
    const q = next.trim();
    latest.current = q;
    clearTimeout(timer.current);
    if (!q) return;
    timer.current = setTimeout(async () => {
      const hits = await search(q);
      if (latest.current === q) setFound({ q, hits });
    }, DEBOUNCE_MS);
  };

  const q = query.trim();
  return {
    query,
    setQuery: update,
    hits: q ? (found?.hits ?? []) : [],
    searching: q !== '' && found?.q !== q,
  };
}
