import Frame from '@/components/admin/Frame';
import HistoryLog from '@/components/admin/HistoryLog';
import Notice from '@/components/admin/Notice';
import Pager from '@/components/admin/Pager';
import { PAGE_SIZE, offsetHref } from '@/lib/admin/view';
import { listAccountNames } from '@/lib/cadre/accounts';
import { CadreError } from '@/lib/cadre/errors';
import { listHistory } from '@/lib/cadre/history';
import styles from '@/styles/admin/DetailPage.module.scss';

/**
 * Show one page of a resource's history as a detail view's tab.
 *
 * `collection` is cadre's path, such as `/positions`, and `path` the tab's own URL,
 * which its pager links to. Only admin reads history; anyone else gets a notice.
 */
export default async function HistoryTab({
  collection,
  id,
  path,
  offset,
}: {
  collection: string;
  id: number;
  path: string;
  offset: number;
}) {
  let page, accounts;
  try {
    [page, accounts] = await Promise.all([
      listHistory(collection, id, offset),
      listAccountNames(),
    ]);
  } catch (error) {
    if (!(error instanceof CadreError && error.status === 403)) throw error;
    return <Notice>Reading history needs admin.</Notice>;
  }
  return (
    <div className={styles.tab}>
      <HistoryLog events={page.results} accounts={accounts} />
      {page.total > PAGE_SIZE && (
        <Frame>
          <Pager
            offset={offset}
            limit={PAGE_SIZE}
            total={page.total}
            hrefFor={offsetHref(path)}
          />
        </Frame>
      )}
    </div>
  );
}
