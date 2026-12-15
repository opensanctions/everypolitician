import { Metadata } from 'next';

import EmptyState from '@/components/admin/EmptyState';
import FilterMenu from '@/components/admin/FilterMenu';
import FilterPill from '@/components/admin/FilterPill';
import Id from '@/components/admin/Id';
import Frame from '@/components/admin/Frame';
import ListSearch from '@/components/admin/ListSearch';
import NewPersonButton from '@/components/admin/NewPersonButton';
import Pager from '@/components/admin/Pager';
import PersonsTable from '@/components/admin/PersonsTable';
import Refused from '@/components/admin/Refused';
import TerritoryFilterMenu from '@/components/admin/TerritoryFilterMenu';
import TerritoryName from '@/components/admin/TerritoryName';
import Toolbar from '@/components/admin/Toolbar';
import { PERSONS_PATH } from '@/lib/admin/paths';
import {
  DEFAULT_SORT,
  PAGE_SIZE,
  sortQuery,
  type SearchValue,
} from '@/lib/admin/view';
import { getMe } from '@/lib/cadre/accounts';
import { formatNumber } from '@/lib/cadre/format';
import { labelsFor } from '@/lib/cadre/labels';
import { readOrRefuse } from '@/lib/cadre/load';
import { canEditData } from '@/lib/cadre/roles';
import {
  PERSON_STATUSES,
  listPersons,
  parsePersonsView,
  personsHref,
  type PersonsView,
} from '@/lib/cadre/persons';

export const metadata: Metadata = { title: 'People' };

type Props = { searchParams: Promise<Record<string, SearchValue>> };

async function load(view: PersonsView) {
  const [page, me] = await Promise.all([
    listPersons({ ...view, ...sortQuery(view, DEFAULT_SORT) }),
    getMe(),
  ]);
  const labels = await labelsFor({
    territories: [
      ...view.territory,
      ...page.results.flatMap((p) => p.country_ids),
    ],
  });
  return { page, territories: labels.territories, me };
}

export default async function PeoplePage({ searchParams }: Props) {
  const view = parsePersonsView(await searchParams);
  const loaded = await readOrRefuse(() => load(view), {
    403: 'Reading persons needs data-viewer.',
  });
  if ('refused' in loaded) {
    return <Refused title="People">{loaded.refused}</Refused>;
  }
  const { page, territories, me } = loaded.item;
  const go = (change: Partial<PersonsView>) =>
    personsHref({ ...view, ...change, offset: 0 });

  return (
    <>
      <Toolbar title="People" meta={formatNumber(page.total)}>
        {canEditData(me) && <NewPersonButton />}
      </Toolbar>
      <div className="d-flex flex-wrap align-items-center gap-2 px-4 py-3">
        <ListSearch
          label="Search people"
          placeholder="Search names, aliases and record keys"
          path={PERSONS_PATH}
          q={view.q}
          params={{
            status: view.status,
            territory: view.territory,
            sort: view.sort,
            order: view.order,
          }}
        />
        <div className="d-flex flex-wrap align-items-center gap-2">
          {view.territory.map((id) => {
            const territory = territories.get(id);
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
            path={PERSONS_PATH}
            params={{
              q: view.q,
              status: view.status,
              sort: view.sort,
              order: view.order,
            }}
          />
          <FilterMenu
            label="Status"
            options={PERSON_STATUSES.map((status) => ({
              label: status,
              href: go({ status: [status] }),
              current: view.status.includes(status),
            }))}
          />
        </div>
      </div>
      <div className="px-4 pb-4">
        <Frame>
          <PersonsTable
            sorting={{
              current: view,
              fallback: DEFAULT_SORT,
              hrefFor: (next) => go({ sort: next.sort, order: next.order }),
            }}
            persons={page.results}
            countries={territories}
          />
          {page.results.length === 0 && (
            <EmptyState title="No people match.">
              Search covers names in every language, record keys such as a QID,
              and the positions a person held.
            </EmptyState>
          )}
          <Pager
            offset={view.offset}
            limit={PAGE_SIZE}
            total={page.total}
            hrefFor={(offset) => personsHref({ ...view, offset })}
          />
        </Frame>
      </div>
    </>
  );
}
