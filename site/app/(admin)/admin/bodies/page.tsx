import { Metadata } from 'next';

import BodiesTable from '@/components/admin/BodiesTable';
import BodyTypeName from '@/components/admin/BodyTypeName';
import EmptyState from '@/components/admin/EmptyState';
import FilterMenu from '@/components/admin/FilterMenu';
import FilterPill from '@/components/admin/FilterPill';
import Frame from '@/components/admin/Frame';
import Id from '@/components/admin/Id';
import ListSearch from '@/components/admin/ListSearch';
import NewBodyButton from '@/components/admin/NewBodyButton';
import Pager from '@/components/admin/Pager';
import Refused from '@/components/admin/Refused';
import TerritoryFilterMenu from '@/components/admin/TerritoryFilterMenu';
import TerritoryName from '@/components/admin/TerritoryName';
import Toolbar from '@/components/admin/Toolbar';
import {
  DEFAULT_SORT,
  PAGE_SIZE,
  sortQuery,
  type SearchValue,
} from '@/lib/admin/view';
import { BODIES_PATH } from '@/lib/admin/paths';
import {
  bodiesHref,
  listBodies,
  parseBodiesView,
  type BodiesView,
} from '@/lib/cadre/bodies';
import { getMe } from '@/lib/cadre/accounts';
import { formatNumber } from '@/lib/cadre/format';
import { bodyTypeLabels, labelsFor, listBodyTypes } from '@/lib/cadre/labels';
import { readOrRefuse } from '@/lib/cadre/load';
import { territoryOption } from '@/lib/cadre/territories';
import { canEditData } from '@/lib/cadre/roles';

export const metadata: Metadata = { title: 'Bodies' };

type Props = { searchParams: Promise<Record<string, SearchValue>> };

async function load(view: BodiesView) {
  const [page, types, typeLabels, me] = await Promise.all([
    listBodies({ ...view, ...sortQuery(view, DEFAULT_SORT) }),
    listBodyTypes(),
    bodyTypeLabels(),
    getMe(),
  ]);
  const labels = await labelsFor({
    territories: [
      ...page.results.map((b) => b.territory_id),
      ...view.territory,
    ],
    bodies: page.results.map((b) => b.parent_id),
  });
  return { page, types, typeLabels, labels, me };
}

export default async function BodiesPage({ searchParams }: Props) {
  const view = parseBodiesView(await searchParams);
  const loaded = await readOrRefuse(() => load(view), {
    403: 'Reading bodies needs data-viewer.',
  });
  if ('refused' in loaded) {
    return <Refused title="Bodies">{loaded.refused}</Refused>;
  }
  const { page, types, typeLabels, labels, me } = loaded.item;
  const go = (change: Partial<BodiesView>) =>
    bodiesHref({ ...view, ...change, offset: 0 });
  const filtered =
    view.territory.length === 1
      ? labels.territories.get(view.territory[0])
      : undefined;

  return (
    <>
      <Toolbar title="Bodies" meta={formatNumber(page.total)}>
        {canEditData(me) && (
          <NewBodyButton
            territory={filtered ? territoryOption(filtered) : null}
          />
        )}
      </Toolbar>
      <div className="d-flex flex-wrap align-items-center gap-2 px-4 py-3">
        <ListSearch
          label="Search bodies"
          placeholder="Search names, aliases and record keys"
          path={BODIES_PATH}
          q={view.q}
          params={{
            type: view.type,
            territory: view.territory,
            sort: view.sort,
            order: view.order,
          }}
        />
        <div className="d-flex flex-wrap align-items-center gap-2">
          {view.territory.map((id) => {
            const territory = labels.territories.get(id);
            return (
              <FilterPill
                key={`territory-${id}`}
                name="Territory"
                removeHref={go({
                  territory: view.territory.filter((t) => t !== id),
                })}
              >
                {territory ? (
                  <TerritoryName territory={territory} />
                ) : (
                  <Id id={id} />
                )}
              </FilterPill>
            );
          })}
          {view.type.map((code) => (
            <FilterPill
              key={`type-${code}`}
              name="Type"
              removeHref={go({ type: view.type.filter((t) => t !== code) })}
            >
              <BodyTypeName code={code} label={typeLabels.get(code)} />
            </FilterPill>
          ))}
          <TerritoryFilterMenu
            path={BODIES_PATH}
            params={{
              q: view.q,
              type: view.type,
              sort: view.sort,
              order: view.order,
            }}
          />
          <FilterMenu
            label="Type"
            options={types.map((t) => ({
              code: t.code,
              label: t.label,
              href: go({ type: [t.code] }),
              current: view.type.includes(t.code),
            }))}
          />
        </div>
      </div>
      <div className="px-4 pb-4">
        <Frame>
          <BodiesTable
            sorting={{
              current: view,
              fallback: DEFAULT_SORT,
              hrefFor: (next) => go({ sort: next.sort, order: next.order }),
            }}
            bodies={page.results}
            typeLabels={typeLabels}
            territories={labels.territories}
            parents={labels.bodies}
          />
          {page.results.length === 0 && (
            <EmptyState title="No bodies match.">
              Search covers names in every language and record keys such as
              Q11010.
            </EmptyState>
          )}
          <Pager
            offset={view.offset}
            limit={PAGE_SIZE}
            total={page.total}
            hrefFor={(offset) => bodiesHref({ ...view, offset })}
          />
        </Frame>
      </div>
    </>
  );
}
