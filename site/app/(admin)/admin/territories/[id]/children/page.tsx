import Link from 'next/link';

import Pager from '@/components/admin/Pager';
import TerritoriesTable from '@/components/admin/TerritoriesTable';
import {
  offset as readOffset,
  viewHref,
  type SearchValue,
} from '@/lib/admin/view';
import {
  PAGE_SIZE,
  TERRITORIES_PATH,
  listTerritories,
  loadTerritory,
  territoriesHref,
} from '@/lib/cadre/territories';
import styles from '@/styles/admin/DetailPage.module.scss';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function TerritoryChildrenPage({
  params,
  searchParams,
}: Props) {
  const loaded = await loadTerritory((await params).id);
  if ('refused' in loaded) return null;
  const { territory } = loaded;
  const offset = readOffset((await searchParams).offset);
  const page = await listTerritories({ parent: [territory.id], offset });
  const parents = new Map([[territory.id, territory]]);
  const base = `${TERRITORIES_PATH}${territory.id}/children/`;

  return (
    <div className={styles.tab}>
      <div className={styles.strip}>
        <Link href={territoriesHref({ parent: [territory.id] })}>
          Open in list
        </Link>
      </div>
      <div className={styles.frame}>
        <TerritoriesTable
          territories={page.results}
          parents={parents}
          parentHref={(id) => territoriesHref({ parent: [id] })}
        />
        {page.results.length === 0 && (
          <p className={styles.empty}>No territories below this one.</p>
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
