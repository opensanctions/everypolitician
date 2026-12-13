import Link from 'next/link';

import EmptyState from '@/components/admin/EmptyState';
import Frame from '@/components/admin/Frame';
import Pager from '@/components/admin/Pager';
import PersonsTable from '@/components/admin/PersonsTable';
import { territoryHref } from '@/lib/admin/paths';
import {
  PAGE_SIZE,
  offset as readOffset,
  offsetHref,
  type SearchValue,
} from '@/lib/admin/view';
import { labelsFor } from '@/lib/cadre/labels';
import { listPersons, personsHref } from '@/lib/cadre/persons';
import { loadTerritory } from '@/lib/cadre/territories';

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, SearchValue>>;
};

export default async function TerritoryPeoplePage({
  params,
  searchParams,
}: Props) {
  const loaded = await loadTerritory((await params).id);
  if ('refused' in loaded) return null;
  const territory = loaded.item;
  const offset = readOffset((await searchParams).offset);
  const page = await listPersons({ territory: [territory.id], offset });
  const { territories } = await labelsFor({
    territories: page.results.flatMap((p) => p.country_ids),
  });

  return (
    <div className="d-flex flex-column gap-2">
      <div className="d-flex justify-content-end small">
        <Link href={personsHref({ territory: [territory.id] })}>
          Open in People
        </Link>
      </div>
      <Frame>
        <PersonsTable persons={page.results} countries={territories} />
        {page.results.length === 0 && (
          <EmptyState title="No one held office here or below, or is of it." />
        )}
        <Pager
          offset={offset}
          limit={PAGE_SIZE}
          total={page.total}
          hrefFor={offsetHref(`${territoryHref(territory.id)}people/`)}
        />
      </Frame>
    </div>
  );
}
