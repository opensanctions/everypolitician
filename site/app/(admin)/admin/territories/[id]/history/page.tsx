import Frame from '@/components/admin/Frame';
import HistoryLog from '@/components/admin/HistoryLog';
import Notice from '@/components/admin/Notice';
import Pager from '@/components/admin/Pager';
import { territoryHref } from '@/lib/admin/paths';
import {
  PAGE_SIZE,
  offset as readOffset,
  offsetHref,
  type SearchValue,
} from '@/lib/admin/view';
import { CadreError } from '@/lib/cadre/errors';
import { listHistory } from '@/lib/cadre/history';
import { loadTerritory } from '@/lib/cadre/territories';
import styles from '@/styles/admin/DetailPage.module.scss';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function TerritoryHistoryPage({
  params,
  searchParams,
}: Props) {
  const loaded = await loadTerritory((await params).id);
  if ('refused' in loaded) return null;
  const territory = loaded.item;
  const offset = readOffset((await searchParams).offset);
  let page;
  try {
    page = await listHistory('/territories', territory.id, offset);
  } catch (error) {
    if (!(error instanceof CadreError && error.status === 403)) throw error;
    return <Notice>Reading history needs admin.</Notice>;
  }

  return (
    <div className={styles.tab}>
      <HistoryLog events={page.results} />
      {page.total > PAGE_SIZE && (
        <Frame>
          <Pager
            offset={offset}
            limit={PAGE_SIZE}
            total={page.total}
            hrefFor={offsetHref(`${territoryHref(territory.id)}history/`)}
          />
        </Frame>
      )}
    </div>
  );
}
