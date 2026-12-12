import EmptyState from '@/components/admin/EmptyState';
import Frame from '@/components/admin/Frame';
import Pager from '@/components/admin/Pager';
import TenuresTable from '@/components/admin/TenuresTable';
import { personHref } from '@/lib/admin/paths';
import {
  PAGE_SIZE,
  offset as readOffset,
  offsetHref,
  type SearchValue,
} from '@/lib/admin/view';
import { labelsFor } from '@/lib/cadre/labels';
import { loadPerson } from '@/lib/cadre/persons';
import { listTenures } from '@/lib/cadre/tenures';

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
  const offset = readOffset((await searchParams).offset);
  const page = await listTenures({ person: person.id, offset });
  const { positions } = await labelsFor({
    positions: page.results.map((t) => t.position_id),
  });
  const { territories } = await labelsFor({
    territories: [...positions.values()].map((p) => p.territory_id),
  });

  return (
    <Frame>
      <TenuresTable
        tenures={page.results}
        positions={positions}
        territories={territories}
      />
      {page.results.length === 0 && <EmptyState title="No tenures." />}
      <Pager
        offset={offset}
        limit={PAGE_SIZE}
        total={page.total}
        hrefFor={offsetHref(`${personHref(person.id)}tenures/`)}
      />
    </Frame>
  );
}
