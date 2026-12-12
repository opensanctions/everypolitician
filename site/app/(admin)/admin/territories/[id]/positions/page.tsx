import Link from 'next/link';

import EmptyState from '@/components/admin/EmptyState';
import Frame from '@/components/admin/Frame';
import Pager from '@/components/admin/Pager';
import PositionsTable from '@/components/admin/PositionsTable';
import { territoryHref } from '@/lib/admin/paths';
import {
  PAGE_SIZE,
  offset as readOffset,
  offsetHref,
  type SearchValue,
} from '@/lib/admin/view';
import { labelsFor, positionTypeLabels } from '@/lib/cadre/labels';
import {
  listPositions,
  parsePositionsView,
  positionsHref,
} from '@/lib/cadre/positions';
import { loadTerritory } from '@/lib/cadre/territories';
import styles from '@/styles/admin/DetailPage.module.scss';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function TerritoryPositionsPage({
  params,
  searchParams,
}: Props) {
  const loaded = await loadTerritory((await params).id);
  if ('refused' in loaded) return null;
  const territory = loaded.item;
  const offset = readOffset((await searchParams).offset);
  const view = { ...parsePositionsView({}), territory: [territory.id], offset };
  const [page, typeLabels] = await Promise.all([
    listPositions(view),
    positionTypeLabels(),
  ]);
  const labels = await labelsFor({
    territories: [territory.id],
    bodies: page.results.map((p) => p.body_id),
  });

  return (
    <div className={styles.tab}>
      <div className={styles.strip}>
        <Link href={positionsHref({ ...view, offset: 0 })}>
          Open in Positions
        </Link>
      </div>
      <Frame>
        <PositionsTable
          positions={page.results}
          view={view}
          typeLabels={typeLabels}
          territories={labels.territories}
          bodies={labels.bodies}
        />
        {page.results.length === 0 && (
          <EmptyState title="No positions in this territory." />
        )}
        <Pager
          offset={offset}
          limit={PAGE_SIZE}
          total={page.total}
          hrefFor={offsetHref(`${territoryHref(territory.id)}positions/`)}
        />
      </Frame>
    </div>
  );
}
