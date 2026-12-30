import Link from 'next/link';

import EmptyState from '@/components/admin/EmptyState';
import Frame from '@/components/admin/Frame';
import HolderAdd from '@/components/admin/HolderAdd';
import Pager from '@/components/admin/Pager';
import TenureDialogFor from '@/components/admin/TenureDialogFor';
import TenuresTable from '@/components/admin/TenuresTable';
import { positionHref } from '@/lib/admin/paths';
import {
  PAGE_SIZE,
  offset as readOffset,
  sortQuery,
  sorting,
  text,
  viewHref,
  type SearchValue,
} from '@/lib/admin/view';
import { getMe } from '@/lib/cadre/accounts';
import { PERSON_STATUSES } from '@/lib/cadre/persons';
import { labelsFor } from '@/lib/cadre/labels';
import { loadPosition } from '@/lib/cadre/positions';
import { canEditData } from '@/lib/cadre/roles';
import {
  DEFAULT_TENURE_SORT,
  HOLDER_SORTS,
  listTenures,
} from '@/lib/cadre/tenures';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function PositionHoldersPage({
  params,
  searchParams,
}: Props) {
  const loaded = await loadPosition((await params).id);
  if ('refused' in loaded) return null;
  const position = loaded.item;
  const query = await searchParams;
  const offset = readOffset(query.offset);
  const opened = text(query.tenure);
  const removed = text(query.removed) === '1' ? '1' : undefined;
  const sorted = sorting(query, HOLDER_SORTS, DEFAULT_TENURE_SORT);
  const [page, me] = await Promise.all([
    listTenures({
      position: position.id,
      personStatus: removed
        ? undefined
        : PERSON_STATUSES.filter((s) => s !== 'removed'),
      ...sortQuery(sorted, DEFAULT_TENURE_SORT),
      offset,
    }),
    getMe(),
  ]);
  const { persons } = await labelsFor({
    persons: page.results.map((t) => t.person_id),
  });
  const path = `${positionHref(position.id)}holders/`;
  const at = offset || undefined;
  const removedToggle = removed ? undefined : '1';

  return (
    <div className="d-flex flex-column gap-2">
      <div className="d-flex justify-content-end align-items-center gap-2 small">
        <Link
          href={viewHref(path, { removed: removedToggle, ...sorted })}
          className={`btn btn-sm btn-outline-secondary${removed ? ' active' : ''}`}
          aria-current={removed ? 'page' : undefined}
        >
          Show removed
        </Link>
        {canEditData(me) && <HolderAdd positionId={position.id} />}
      </div>
      <Frame>
        <TenuresTable
          tenures={page.results}
          persons={persons}
          sorting={{
            current: sorted,
            fallback: DEFAULT_TENURE_SORT,
            hrefFor: (next) => viewHref(path, { removed, ...next }),
          }}
          tenureHref={(tenure) =>
            viewHref(path, { removed, ...sorted, offset: at, tenure })
          }
        />
        {page.results.length === 0 && <EmptyState title="No holders." />}
        <Pager
          offset={offset}
          limit={PAGE_SIZE}
          total={page.total}
          hrefFor={(next) =>
            viewHref(path, { removed, ...sorted, offset: next || undefined })
          }
        />
      </Frame>
      {opened && (
        <TenureDialogFor
          id={opened}
          closeHref={viewHref(path, { removed, ...sorted, offset: at })}
        />
      )}
    </div>
  );
}
