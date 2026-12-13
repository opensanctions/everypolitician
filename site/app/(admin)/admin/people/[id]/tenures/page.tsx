import EmptyState from '@/components/admin/EmptyState';
import Frame from '@/components/admin/Frame';
import Pager from '@/components/admin/Pager';
import TenureDialog from '@/components/admin/TenureDialog';
import TenuresTable from '@/components/admin/TenuresTable';
import { personHref } from '@/lib/admin/paths';
import {
  PAGE_SIZE,
  offset as readOffset,
  offsetHref,
  text,
  viewHref,
  type SearchValue,
} from '@/lib/admin/view';
import { labelsFor } from '@/lib/cadre/labels';
import { loadPerson } from '@/lib/cadre/persons';
import { listTenures, loadTenureView } from '@/lib/cadre/tenures';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function PersonTenuresPage({
  params,
  searchParams,
}: Props) {
  const loaded = await loadPerson((await params).id);
  if ('refused' in loaded) return null;
  const person = loaded.item;
  const query = await searchParams;
  const offset = readOffset(query.offset);
  const opened = text(query.tenure);
  const [page, view] = await Promise.all([
    listTenures({ person: person.id, offset }),
    opened ? loadTenureView(opened) : null,
  ]);
  const { positions } = await labelsFor({
    positions: page.results.map((t) => t.position_id),
  });
  const { territories } = await labelsFor({
    territories: [...positions.values()].map((p) => p.territory_id),
  });

  const path = `${personHref(person.id)}tenures/`;
  const at = offset || undefined;

  return (
    <Frame>
      <TenuresTable
        tenures={page.results}
        positions={positions}
        territories={territories}
        tenureHref={(tenure) => viewHref(path, { offset: at, tenure })}
      />
      {page.results.length === 0 && <EmptyState title="No tenures." />}
      <Pager
        offset={offset}
        limit={PAGE_SIZE}
        total={page.total}
        hrefFor={offsetHref(path)}
      />
      {view && (
        <TenureDialog view={view} closeHref={viewHref(path, { offset: at })} />
      )}
    </Frame>
  );
}
