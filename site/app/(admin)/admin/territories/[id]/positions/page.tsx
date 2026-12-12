import Link from 'next/link';

import Pager from '@/components/admin/Pager';
import PositionsTable from '@/components/admin/PositionsTable';
import {
  offset as readOffset,
  viewHref,
  type SearchValue,
} from '@/lib/admin/view';
import { labelsFor, positionTypeLabels } from '@/lib/cadre/labels';
import {
  PAGE_SIZE,
  listPositions,
  parsePositionsView,
  positionsHref,
} from '@/lib/cadre/positions';
import { TERRITORIES_PATH, loadTerritory } from '@/lib/cadre/territories';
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
  const { territory } = loaded;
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
  const base = `${TERRITORIES_PATH}${territory.id}/positions/`;

  return (
    <div className={styles.tab}>
      <div className={styles.strip}>
        <Link href={positionsHref({ ...view, offset: 0 })}>
          Open in Positions
        </Link>
      </div>
      <div className={styles.frame}>
        <PositionsTable
          positions={page.results}
          view={view}
          typeLabels={typeLabels}
          territories={labels.territories}
          bodies={labels.bodies}
        />
        {page.results.length === 0 && (
          <p className={styles.empty}>No positions in this territory.</p>
        )}
        <Pager
          offset={offset}
          limit={PAGE_SIZE}
          total={page.total}
          hrefFor={(next) => viewHref(base, { offset: next || undefined })}
        />
      </div>
    </div>
  );
}
