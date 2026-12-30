'use client';

import { useRef, useState } from 'react';

const DEBOUNCE_MS = 200;

/** A search as the picker shows it: the query, its hits, and whether one is running. */
export type Search<T> = {
  query: string;
  setQuery: (next: string) => void;
  hits: T[];
  searching: boolean;
};

/**
 * Search cadre as the user types, for a picker whose options are too many to send.
 *
 * While a search runs the previous hits stay on screen, and an answer to an older
 * query, arriving late, never replaces a newer one. A search that fails shows no
 * hits rather than searching forever.
 */
export function useSearch<T>(search: (q: string) => Promise<T[]>): Search<T> {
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
      let hits: T[] = [];
      try {
        hits = await search(q);
      } finally {
        if (latest.current === q) setFound({ q, hits });
      }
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

/** Say why a searched picker lists nothing: nothing typed, still searching, or no match. */
export function searchEmpty(
  { query, searching }: Search<unknown>,
  what: string,
  noun: string,
): string {
  if (!query.trim()) return `Start typing ${what}.`;
  return searching ? 'Searching…' : `No ${noun} matches.`;
}
