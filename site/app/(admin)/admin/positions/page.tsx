import { Metadata } from 'next';

import EmptyState from '@/components/admin/EmptyState';
import FilterMenu from '@/components/admin/FilterMenu';
import FilterPill from '@/components/admin/FilterPill';
import Id from '@/components/admin/Id';
import Frame from '@/components/admin/Frame';
import ListSearch from '@/components/admin/ListSearch';
import NewPositionButton from '@/components/admin/NewPositionButton';
import Pager from '@/components/admin/Pager';
import PositionsTable from '@/components/admin/PositionsTable';
import PositionTypeName from '@/components/admin/PositionTypeName';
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
import { POSITIONS_PATH } from '@/lib/admin/paths';
import { getMe } from '@/lib/cadre/accounts';
import { formatNumber } from '@/lib/cadre/format';
import {
  labelsFor,
  listPositionTypes,
  positionTypeLabels,
} from '@/lib/cadre/labels';
import { readOrRefuse } from '@/lib/cadre/load';
import { territoryOption } from '@/lib/cadre/territories';
import { canEditData } from '@/lib/cadre/roles';
import {
  STATUSES,
  listPositions,
  parsePositionsView,
  positionsHref,
  type PositionsView,
} from '@/lib/cadre/positions';

export const metadata: Metadata = { title: 'Positions' };

type Props = { searchParams: Promise<Record<string, SearchValue>> };

async function load(view: PositionsView) {
  const [page, types, typeLabels, me] = await Promise.all([
    listPositions({ ...view, ...sortQuery(view, DEFAULT_SORT) }),
    listPositionTypes(),
    positionTypeLabels(),
    getMe(),
  ]);
  const labels = await labelsFor({
    territories: [
      ...page.results.map((p) => p.territory_id),
      ...view.territory,
    ],
    bodies: [...page.results.map((p) => p.body_id), ...view.body],
  });
  return { page, types, typeLabels, labels, me };
}

export default async function PositionsPage({ searchParams }: Props) {
  const view = parsePositionsView(await searchParams);
  const loaded = await readOrRefuse(() => load(view), {
    403: 'Reading positions needs data-viewer.',
  });
  if ('refused' in loaded) {
    return <Refused title="Positions">{loaded.refused}</Refused>;
  }
  const { page, types, typeLabels, labels, me } = loaded.item;
  const go = (change: Partial<PositionsView>) =>
    positionsHref({ ...view, ...change, offset: 0 });
  const filtered =
    view.territory.length === 1
      ? labels.territories.get(view.territory[0])
      : undefined;
  const unaligned = view.aligned === 'false' && view.type.length === 0;

  return (
    <>
      <Toolbar title="Positions" meta={formatNumber(page.total)}>
        {canEditData(me) && (
          <NewPositionButton
            territory={filtered ? territoryOption(filtered) : null}
          />
        )}
      </Toolbar>
      <div className="d-flex flex-wrap align-items-center gap-2 px-4 py-3">
        <ListSearch
          label="Search positions"
          placeholder="Search names, aliases and record keys"
          path={POSITIONS_PATH}
          q={view.q}
          params={{
            type: view.type,
            aligned: view.aligned,
            status: view.status,
            territory: view.territory,
            body: view.body,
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
          {view.body.map((id) => (
            <FilterPill
              key={`body-${id}`}
              name="Body"
              removeHref={go({ body: view.body.filter((b) => b !== id) })}
            >
              {labels.bodies.get(id)?.label ?? <Id id={id} />}
            </FilterPill>
          ))}
          {view.type.map((code) => (
            <FilterPill
              key={`type-${code}`}
              name="Type"
              removeHref={go({ type: view.type.filter((t) => t !== code) })}
            >
              <PositionTypeName code={code} label={typeLabels.get(code)} />
            </FilterPill>
          ))}
          {view.aligned && (
            <FilterPill name="Type" removeHref={go({ aligned: undefined })}>
              {view.aligned === 'false' ? 'not aligned' : 'aligned'}
            </FilterPill>
          )}
          {view.status.map((status) => (
            <FilterPill
              key={`status-${status}`}
              name="Status"
              removeHref={go({
                status: view.status.filter((s) => s !== status),
              })}
            >
              {status}
            </FilterPill>
          ))}
          <TerritoryFilterMenu
            path={POSITIONS_PATH}
            params={{
              q: view.q,
              type: view.type,
              aligned: view.aligned,
              status: view.status,
              body: view.body,
              sort: view.sort,
              order: view.order,
            }}
          />
          <FilterMenu
            label="Type"
            options={[
              {
                label: 'not aligned',
                href: go({ type: [], aligned: 'false' }),
                current: unaligned,
              },
              ...types.map((t) => ({
                code: t.code,
                label: t.label,
                href: go({ type: [t.code], aligned: undefined }),
                current: view.type.includes(t.code),
              })),
            ]}
          />
          <FilterMenu
            label="Status"
            options={STATUSES.map((status) => ({
              label: status,
              href: go({ status: [status] }),
              current: view.status.includes(status),
            }))}
          />
        </div>
      </div>
      <div className="px-4 pb-4">
        <Frame>
          <PositionsTable
            sorting={{
              current: view,
              fallback: DEFAULT_SORT,
              hrefFor: (next) => go({ sort: next.sort, order: next.order }),
            }}
            positions={page.results}
            typeLabels={typeLabels}
            territories={labels.territories}
            bodies={labels.bodies}
          />
          {page.results.length === 0 && (
            <EmptyState title="No positions match.">
              Search covers names in every language, record keys such as
              Q1939555, and the names of a position&apos;s body and type.
            </EmptyState>
          )}
          <Pager
            offset={view.offset}
            limit={PAGE_SIZE}
            total={page.total}
            hrefFor={(offset) => positionsHref({ ...view, offset })}
          />
        </Frame>
      </div>
    </>
  );
}
