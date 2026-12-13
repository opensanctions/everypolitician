import Link from 'next/link';

import EmptyState from '@/components/admin/EmptyState';
import Frame from '@/components/admin/Frame';
import Pager from '@/components/admin/Pager';
import PositionsTable from '@/components/admin/PositionsTable';
import { bodyHref } from '@/lib/admin/paths';
import {
  PAGE_SIZE,
  offset as readOffset,
  offsetHref,
  type SearchValue,
} from '@/lib/admin/view';
import { loadBody } from '@/lib/cadre/bodies';
import { labelsFor, positionTypeLabels } from '@/lib/cadre/labels';
import { listPositions, positionsHref } from '@/lib/cadre/positions';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function BodyPositionsPage({
  params,
  searchParams,
}: Props) {
  const loaded = await loadBody((await params).id);
  if ('refused' in loaded) return null;
  const body = loaded.item;
  const offset = readOffset((await searchParams).offset);
  const view = { body: [body.id], offset };
  const [page, typeLabels] = await Promise.all([
    listPositions(view),
    positionTypeLabels(),
  ]);
  const labels = await labelsFor({
    territories: page.results.map((p) => p.territory_id),
    bodies: [body.id],
  });

  return (
    <div className="d-flex flex-column gap-2">
      <div className="d-flex justify-content-end small">
        <Link href={positionsHref({ ...view, offset: 0 })}>
          Open in Positions
        </Link>
      </div>
      <Frame>
        <PositionsTable
          positions={page.results}
          typeLabels={typeLabels}
          territories={labels.territories}
          bodies={labels.bodies}
        />
        {page.results.length === 0 && (
          <EmptyState title="No positions in this body." />
        )}
        <Pager
          offset={offset}
          limit={PAGE_SIZE}
          total={page.total}
          hrefFor={offsetHref(`${bodyHref(body.id)}positions/`)}
        />
      </Frame>
    </div>
  );
}
