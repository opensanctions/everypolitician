import 'server-only';

import { cache } from 'react';

import { cadreFetch } from '@/lib/cadre/client';
import { readOrRefuse } from '@/lib/cadre/load';
import type {
  PositionPage,
  PositionPageCreate,
  PositionPageWrite,
} from '@/lib/cadre/types';

/** Share a position's pages between the tab count and its page. */
export const loadPositionPages = cache((positionId: number) =>
  readOrRefuse(() => listPositionPages(positionId), {
    403: 'Reading pages needs data-viewer.',
    404: 'The pages are unavailable for this position.',
    500: 'Cadre could not load the pages.',
  }),
);

/** List the URLs that may describe a position, oldest first. */
export function listPositionPages(positionId: number): Promise<PositionPage[]> {
  return cadreFetch(`/positions/${positionId}/pages`);
}

/** Add a page to a position; cadre refuses a URL the position already has. */
export function createPositionPage(
  positionId: number,
  page: Pick<PositionPageCreate, 'url' | 'method'>,
  note?: string,
): Promise<PositionPage> {
  return cadreFetch(`/positions/${positionId}/pages`, {
    method: 'POST',
    body: { ...page, audit: note ? { note } : undefined },
  });
}

/** Change the fields given of one of a position's pages, its URL included. */
export function writePositionPage(
  positionId: number,
  pageId: number,
  change: Partial<Pick<PositionPageWrite, 'url' | 'status' | 'method'>>,
  note?: string,
): Promise<PositionPage> {
  return cadreFetch(`/positions/${positionId}/pages/${pageId}`, {
    method: 'PATCH',
    body: { ...change, audit: note ? { note } : undefined },
  });
}
