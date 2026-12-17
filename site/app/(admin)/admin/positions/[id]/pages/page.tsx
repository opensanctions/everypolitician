import EmptyState from '@/components/admin/EmptyState';
import Frame from '@/components/admin/Frame';
import Notice from '@/components/admin/Notice';
import Pager from '@/components/admin/Pager';
import PositionPageAdd from '@/components/admin/PositionPageAdd';
import PositionPagesTable from '@/components/admin/PositionPagesTable';
import { positionHref } from '@/lib/admin/paths';
import {
  PAGE_SIZE,
  offset as readOffset,
  offsetHref,
  type SearchValue,
} from '@/lib/admin/view';
import { getMe } from '@/lib/cadre/accounts';
import { loadPositionPages } from '@/lib/cadre/positionPages';
import { loadPosition } from '@/lib/cadre/positions';
import { canEditData } from '@/lib/cadre/roles';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function PositionPagesPage({
  params,
  searchParams,
}: Props) {
  const loaded = await loadPosition((await params).id);
  if ('refused' in loaded) return null;
  const position = loaded.item;
  const [listed, me] = await Promise.all([
    loadPositionPages(position.id),
    getMe(),
  ]);
  if ('refused' in listed) return <Notice>{listed.refused}</Notice>;
  const pages = listed.item;
  const editable = canEditData(me);
  const offset = readOffset((await searchParams).offset);

  return (
    <div className="d-flex flex-column gap-2">
      {editable && (
        <div className="d-flex justify-content-end">
          <PositionPageAdd positionId={position.id} />
        </div>
      )}
      <Frame>
        <PositionPagesTable
          pages={pages.slice(offset, offset + PAGE_SIZE)}
          editable={editable}
        />
        {pages.length === 0 && <EmptyState title="No pages recorded." />}
        <Pager
          offset={offset}
          limit={PAGE_SIZE}
          total={pages.length}
          hrefFor={offsetHref(`${positionHref(position.id)}pages/`)}
        />
      </Frame>
    </div>
  );
}
