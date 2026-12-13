import EmptyState from '@/components/admin/EmptyState';
import Frame from '@/components/admin/Frame';
import HolderAdd from '@/components/admin/HolderAdd';
import Pager from '@/components/admin/Pager';
import TenureDialog from '@/components/admin/TenureDialog';
import TenuresTable from '@/components/admin/TenuresTable';
import { positionHref } from '@/lib/admin/paths';
import {
  PAGE_SIZE,
  offset as readOffset,
  offsetHref,
  text,
  viewHref,
  type SearchValue,
} from '@/lib/admin/view';
import { getMe } from '@/lib/cadre/accounts';
import { labelsFor } from '@/lib/cadre/labels';
import { loadPosition } from '@/lib/cadre/positions';
import { canEditData } from '@/lib/cadre/roles';
import { listTenures, loadTenureView } from '@/lib/cadre/tenures';
import styles from '@/styles/admin/DetailPage.module.scss';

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
  const [page, me, view] = await Promise.all([
    listTenures({ position: position.id, offset }),
    getMe(),
    opened ? loadTenureView(opened) : null,
  ]);
  const { persons } = await labelsFor({
    persons: page.results.map((t) => t.person_id),
  });
  const path = `${positionHref(position.id)}holders/`;
  const at = offset || undefined;

  return (
    <div className={styles.tab}>
      {canEditData(me) && (
        <div className={styles.strip}>
          <HolderAdd positionId={position.id} />
        </div>
      )}
      <Frame>
        <TenuresTable
          tenures={page.results}
          persons={persons}
          tenureHref={(tenure) => viewHref(path, { offset: at, tenure })}
        />
        {page.results.length === 0 && <EmptyState title="No holders." />}
        <Pager
          offset={offset}
          limit={PAGE_SIZE}
          total={page.total}
          hrefFor={offsetHref(path)}
        />
      </Frame>
      {view && (
        <TenureDialog view={view} closeHref={viewHref(path, { offset: at })} />
      )}
    </div>
  );
}
