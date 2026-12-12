import 'server-only';

import { PAGE_SIZE } from '@/lib/admin/view';
import { cadreFetch } from '@/lib/cadre/client';
import type { BodyRead } from '@/lib/cadre/types';

/** Return a page of the bodies in a territory, in id order, and how many there are. */
export function listBodies({
  territory,
  offset,
}: {
  territory: number;
  offset: number;
}): Promise<{ results: BodyRead[]; total: number }> {
  return cadreFetch('/bodies', {
    query: { limit: PAGE_SIZE, offset, territory },
  });
}
