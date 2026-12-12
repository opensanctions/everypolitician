import BodiesTable from '@/components/admin/BodiesTable';
import EmptyState from '@/components/admin/EmptyState';
import Frame from '@/components/admin/Frame';
import Pager from '@/components/admin/Pager';
import { territoryHref } from '@/lib/admin/paths';
import {
  PAGE_SIZE,
  offset as readOffset,
  offsetHref,
  type SearchValue,
} from '@/lib/admin/view';
import { listBodies } from '@/lib/cadre/bodies';
import { labelsFor } from '@/lib/cadre/labels';
import { loadTerritory } from '@/lib/cadre/territories';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function TerritoryBodiesPage({
  params,
  searchParams,
}: Props) {
  const loaded = await loadTerritory((await params).id);
  if ('refused' in loaded) return null;
  const territory = loaded.item;
  const offset = readOffset((await searchParams).offset);
  const page = await listBodies({ territory: territory.id, offset });
  const labels = await labelsFor({
    bodies: page.results.map((b) => b.parent_id),
  });

  return (
    <Frame>
      <BodiesTable bodies={page.results} parents={labels.bodies} />
      {page.results.length === 0 && (
        <EmptyState title="No bodies in this territory." />
      )}
      <Pager
        offset={offset}
        limit={PAGE_SIZE}
        total={page.total}
        hrefFor={offsetHref(`${territoryHref(territory.id)}bodies/`)}
      />
    </Frame>
  );
}
