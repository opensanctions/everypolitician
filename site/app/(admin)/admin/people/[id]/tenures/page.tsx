import EmptyState from '@/components/admin/EmptyState';
import Frame from '@/components/admin/Frame';
import Pager from '@/components/admin/Pager';
import TenureDialogFor from '@/components/admin/TenureDialogFor';
import TenuresTable from '@/components/admin/TenuresTable';
import { personHref } from '@/lib/admin/paths';
import {
  PAGE_SIZE,
  offset as readOffset,
  sortQuery,
  sorting,
  text,
  viewHref,
  type SearchValue,
} from '@/lib/admin/view';
import { labelsFor } from '@/lib/cadre/labels';
import { loadPerson } from '@/lib/cadre/persons';
import {
  DEFAULT_TENURE_SORT,
  HELD_SORTS,
  listTenures,
} from '@/lib/cadre/tenures';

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
  const sorted = sorting(query, HELD_SORTS, DEFAULT_TENURE_SORT);
  const page = await listTenures({
    person: person.id,
    ...sortQuery(sorted, DEFAULT_TENURE_SORT),
    offset,
  });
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
        sorting={{
          current: sorted,
          fallback: DEFAULT_TENURE_SORT,
          hrefFor: (next) => viewHref(path, next),
        }}
        tenureHref={(tenure) =>
          viewHref(path, { ...sorted, offset: at, tenure })
        }
      />
      {page.results.length === 0 && <EmptyState title="No tenures." />}
      <Pager
        offset={offset}
        limit={PAGE_SIZE}
        total={page.total}
        hrefFor={(next) =>
          viewHref(path, { ...sorted, offset: next || undefined })
        }
      />
      {opened && (
        <TenureDialogFor
          id={opened}
          closeHref={viewHref(path, { ...sorted, offset: at })}
        />
      )}
    </Frame>
  );
}
