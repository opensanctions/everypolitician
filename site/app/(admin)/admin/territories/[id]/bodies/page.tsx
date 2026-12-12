import BodiesTable from '@/components/admin/BodiesTable';
import Pager from '@/components/admin/Pager';
import {
  offset as readOffset,
  viewHref,
  type SearchValue,
} from '@/lib/admin/view';
import { PAGE_SIZE, listBodies } from '@/lib/cadre/bodies';
import { labelsFor } from '@/lib/cadre/labels';
import { TERRITORIES_PATH, loadTerritory } from '@/lib/cadre/territories';
import styles from '@/styles/admin/DetailPage.module.scss';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function TerritoryBodiesPage({
  params,
  searchParams,
}: Props) {
  const loaded = await loadTerritory((await params).id);
  if ('refused' in loaded) return null;
  const { territory } = loaded;
  const offset = readOffset((await searchParams).offset);
  const page = await listBodies({ territory: territory.id, offset });
  const labels = await labelsFor({
    bodies: page.results.map((b) => b.parent_id),
  });
  const base = `${TERRITORIES_PATH}${territory.id}/bodies/`;

  return (
    <div className={styles.frame}>
      <BodiesTable bodies={page.results} parents={labels.bodies} />
      {page.results.length === 0 && (
        <p className={styles.empty}>No bodies in this territory.</p>
      )}
      <Pager
        offset={offset}
        limit={PAGE_SIZE}
        total={page.total}
        hrefFor={(next) => viewHref(base, { offset: next || undefined })}
      />
    </div>
  );
}
