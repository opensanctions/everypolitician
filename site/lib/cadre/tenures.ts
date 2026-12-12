import 'server-only';

import { PAGE_SIZE } from '@/lib/admin/view';
import { cadreFetch } from '@/lib/cadre/client';
import type { TenureRead } from '@/lib/cadre/types';

/** Return a page of a person's tenures, in id order, and how many there are. */
export function listTenures({
  person,
  offset,
}: {
  person: number;
  offset: number;
}): Promise<{ results: TenureRead[]; total: number }> {
  return cadreFetch('/tenures', {
    query: { limit: PAGE_SIZE, offset, person },
  });
}
