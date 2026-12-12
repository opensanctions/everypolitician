import Link from 'next/link';

import EmptyState from '@/components/admin/EmptyState';
import Frame from '@/components/admin/Frame';
import Pager from '@/components/admin/Pager';
import TerritoriesTable from '@/components/admin/TerritoriesTable';
import { territoryHref } from '@/lib/admin/paths';
import {
  PAGE_SIZE,
  offset as readOffset,
  offsetHref,
  type SearchValue,
} from '@/lib/admin/view';
import {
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
  const territory = loaded.item;
  const offset = readOffset((await searchParams).offset);
  const page = await listTerritories({ parent: [territory.id], offset });

  return (
    <div className={styles.tab}>
      <div className={styles.strip}>
        <Link href={territoriesHref({ parent: [territory.id] })}>
          Open in list
        </Link>
      </div>
      <Frame>
        <TerritoriesTable
          territories={page.results}
          parents={new Map([[territory.id, territory]])}
          parentHref={(id) => territoriesHref({ parent: [id] })}
        />
        {page.results.length === 0 && (
          <EmptyState title="No territories below this one." />
        )}
        <Pager
          offset={offset}
          limit={PAGE_SIZE}
          total={page.total}
          hrefFor={offsetHref(`${territoryHref(territory.id)}children/`)}
        />
      </Frame>
    </div>
  );
}
