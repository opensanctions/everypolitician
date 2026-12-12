import HistoryLog from '@/components/admin/HistoryLog';
import Pager from '@/components/admin/Pager';
import {
  offset as readOffset,
  viewHref,
  type SearchValue,
} from '@/lib/admin/view';
import { CadreError } from '@/lib/cadre/errors';
import {
  PAGE_SIZE,
  TERRITORIES_PATH,
  loadTerritory,
  territoryHistory,
} from '@/lib/cadre/territories';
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
  const { territory } = loaded;
  const offset = readOffset((await searchParams).offset);
  let page;
  try {
    page = await territoryHistory(territory.id, offset);
  } catch (error) {
    if (!(error instanceof CadreError && error.status === 403)) throw error;
    return <p className={styles.empty}>Reading history needs admin.</p>;
  }
  const base = `${TERRITORIES_PATH}${territory.id}/history/`;

  return (
    <div className={styles.tab}>
      <HistoryLog events={page.results} />
      {page.total > PAGE_SIZE && (
        <div className={styles.frame}>
          <Pager
            offset={offset}
            limit={PAGE_SIZE}
            total={page.total}
            hrefFor={(next) => viewHref(base, { offset: next || undefined })}
          />
        </div>
      )}
    </div>
  );
}
