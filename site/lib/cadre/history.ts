import 'server-only';

import { PAGE_SIZE } from '@/lib/admin/view';
import { cadreFetch } from '@/lib/cadre/client';
import type { EventRead } from '@/lib/cadre/types';

/**
 * Return one page of a resource's history from the audit log, newest first.
 *
 * Every resource has one at `{collection}/{id}/history`; cadre lets only admin read
 * it. `collection` is cadre's path, such as `/territories`.
 */
export function listHistory(
  collection: string,
  id: number,
  offset: number,
): Promise<{ results: EventRead[]; total: number }> {
  return cadreFetch(`${collection}/${id}/history`, {
    query: { limit: PAGE_SIZE, offset },
  });
}
