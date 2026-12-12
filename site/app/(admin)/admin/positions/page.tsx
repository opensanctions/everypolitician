import { Metadata } from 'next';

import EmptyState from '@/components/admin/EmptyState';
import FilterMenu from '@/components/admin/FilterMenu';
import FilterPill from '@/components/admin/FilterPill';
import Id from '@/components/admin/Id';
import Frame from '@/components/admin/Frame';
import ListSearch from '@/components/admin/ListSearch';
import Notice from '@/components/admin/Notice';
import Pager from '@/components/admin/Pager';
import PositionsTable from '@/components/admin/PositionsTable';
import TerritoryName from '@/components/admin/TerritoryName';
import Toolbar from '@/components/admin/Toolbar';
import { PAGE_SIZE, type SearchValue } from '@/lib/admin/view';
import { POSITIONS_PATH } from '@/lib/admin/paths';
import { CadreError } from '@/lib/cadre/errors';
import { formatNumber } from '@/lib/cadre/format';
import {
  labelsFor,
  listPositionTypes,
  positionTypeLabels,
} from '@/lib/cadre/labels';
import {
  STATUSES,
  listPositions,
  parsePositionsView,
  positionsHref,
  type PositionsView,
} from '@/lib/cadre/positions';
import styles from '@/styles/admin/ListPage.module.scss';

export const metadata: Metadata = { title: 'Positions' };

type Props = { searchParams: Promise<Record<string, SearchValue>> };

async function load(view: PositionsView) {
  const [page, types, typeLabels] = await Promise.all([
    listPositions(view),
    listPositionTypes(),
    positionTypeLabels(),
  ]);
  const labels = await labelsFor({
    territories: [
      ...page.results.map((p) => p.territory_id),
      ...view.territory,
    ],
    bodies: [...page.results.map((p) => p.body_id), ...view.body],
  });
  return { page, types, typeLabels, labels };
}

export default async function PositionsPage({ searchParams }: Props) {
  const view = parsePositionsView(await searchParams);
  let data;
  try {
    data = await load(view);
  } catch (error) {
    if (!(error instanceof CadreError && error.status === 403)) throw error;
    return (
      <>
        <Toolbar title="Positions" />
        <Notice>Reading positions needs data-viewer.</Notice>
      </>
    );
  }
  const { page, types, typeLabels, labels } = data;
  const go = (change: Partial<PositionsView>) =>
    positionsHref({ ...view, ...change, offset: 0 });
  const unaligned = view.aligned === 'false' && view.type.length === 0;

  return (
    <>
      <Toolbar title="Positions" meta={formatNumber(page.total)} />
      <div className={styles.filters}>
        <div className={styles.search}>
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
            }}
          />
        </div>
        <div className={styles.chips}>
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
              <span title={typeLabels.get(code)}>{code}</span>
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
      <div className={styles.list}>
        <Frame>
          <PositionsTable
            positions={page.results}
            view={view}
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
