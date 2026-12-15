import { Metadata } from 'next';

import EmptyState from '@/components/admin/EmptyState';
import FilterMenu from '@/components/admin/FilterMenu';
import FilterPill from '@/components/admin/FilterPill';
import Frame from '@/components/admin/Frame';
import Id from '@/components/admin/Id';
import ListSearch from '@/components/admin/ListSearch';
import Pager from '@/components/admin/Pager';
import Refused from '@/components/admin/Refused';
import TerritoriesTable from '@/components/admin/TerritoriesTable';
import TerritoryFilterMenu from '@/components/admin/TerritoryFilterMenu';
import TerritoryName from '@/components/admin/TerritoryName';
import Toolbar from '@/components/admin/Toolbar';
import {
  DEFAULT_SORT,
  PAGE_SIZE,
  sortQuery,
  type SearchValue,
} from '@/lib/admin/view';
import { TERRITORIES_PATH } from '@/lib/admin/paths';
import { labelsFor } from '@/lib/cadre/labels';
import { LEVELS, formatNumber } from '@/lib/cadre/format';
import { readOrRefuse } from '@/lib/cadre/load';
import {
  listTerritories,
  parseTerritoriesView,
  territoriesHref,
  type TerritoriesView,
} from '@/lib/cadre/territories';

export const metadata: Metadata = { title: 'Territories' };

type Props = { searchParams: Promise<Record<string, SearchValue>> };

async function load(view: TerritoriesView) {
  const page = await listTerritories({
    ...view,
    ...sortQuery(view, DEFAULT_SORT),
  });
  const labels = await labelsFor({
    territories: [...page.results.map((t) => t.parent_id), ...view.parent],
  });
  return { page, parents: labels.territories };
}

export default async function TerritoriesPage({ searchParams }: Props) {
  const view = parseTerritoriesView(await searchParams);
  const loaded = await readOrRefuse(() => load(view), {
    403: 'Reading territories needs data-viewer.',
  });
  if ('refused' in loaded) {
    return <Refused title="Territories">{loaded.refused}</Refused>;
  }
  const { page, parents } = loaded.item;
  const go = (change: Partial<TerritoriesView>) =>
    territoriesHref({ ...view, ...change, offset: 0 });

  return (
    <>
      <Toolbar title="Territories" meta={formatNumber(page.total)} />
      <div className="d-flex flex-wrap align-items-center gap-2 px-4 py-3">
        <ListSearch
          label="Search territories"
          placeholder="Search names, aliases, codes and record keys"
          path={TERRITORIES_PATH}
          q={view.q}
          params={{
            level: view.level,
            parent: view.parent,
            sort: view.sort,
            order: view.order,
          }}
        />
        <div className="d-flex flex-wrap align-items-center gap-2">
          {view.parent.map((id) => {
            const parent = parents.get(id);
            return (
              <FilterPill
                key={`parent-${id}`}
                name="Parent"
                removeHref={go({
                  parent: view.parent.filter((p) => p !== id),
                })}
              >
                {parent ? <TerritoryName territory={parent} /> : <Id id={id} />}
              </FilterPill>
            );
          })}
          {view.level.map((level) => (
            <FilterPill
              key={`level-${level}`}
              name="Level"
              removeHref={go({ level: view.level.filter((l) => l !== level) })}
            >
              {level}
            </FilterPill>
          ))}
          <TerritoryFilterMenu
            label="Parent"
            name="parent"
            path={TERRITORIES_PATH}
            params={{
              q: view.q,
              level: view.level,
              sort: view.sort,
              order: view.order,
            }}
          />
          <FilterMenu
            label="Level"
            options={LEVELS.map((level) => ({
              label: level,
              href: go({ level: [level] }),
              current: view.level.includes(level),
            }))}
          />
        </div>
      </div>
      <div className="px-4 pb-4">
        <Frame>
          <TerritoriesTable
            sorting={{
              current: view,
              fallback: DEFAULT_SORT,
              hrefFor: (next) => go({ sort: next.sort, order: next.order }),
            }}
            territories={page.results}
            parents={parents}
            parentHref={(id) => go({ parent: [id] })}
          />
          {page.results.length === 0 && (
            <EmptyState title="No territories match.">
              Search covers names in every language, codes such as de-bw and
              record keys such as Q985.
            </EmptyState>
          )}
          <Pager
            offset={view.offset}
            limit={PAGE_SIZE}
            total={page.total}
            hrefFor={(offset) => territoriesHref({ ...view, offset })}
          />
        </Frame>
      </div>
    </>
  );
}
