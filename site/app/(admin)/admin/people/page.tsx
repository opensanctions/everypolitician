import { Metadata } from 'next';

import EmptyState from '@/components/admin/EmptyState';
import FilterMenu from '@/components/admin/FilterMenu';
import FilterPill from '@/components/admin/FilterPill';
import Id from '@/components/admin/Id';
import Frame from '@/components/admin/Frame';
import ListSearch from '@/components/admin/ListSearch';
import Notice from '@/components/admin/Notice';
import Pager from '@/components/admin/Pager';
import PersonsTable from '@/components/admin/PersonsTable';
import TerritoryName from '@/components/admin/TerritoryName';
import Toolbar from '@/components/admin/Toolbar';
import { PERSONS_PATH } from '@/lib/admin/paths';
import { PAGE_SIZE, type SearchValue } from '@/lib/admin/view';
import { CadreError } from '@/lib/cadre/errors';
import { formatNumber } from '@/lib/cadre/format';
import { labelsFor } from '@/lib/cadre/labels';
import {
  PERSON_STATUSES,
  listPersons,
  parsePersonsView,
  personsHref,
  type PersonsView,
} from '@/lib/cadre/persons';
import styles from '@/styles/admin/ListPage.module.scss';

export const metadata: Metadata = { title: 'People' };

type Props = { searchParams: Promise<Record<string, SearchValue>> };

async function load(view: PersonsView) {
  const [page, labels] = await Promise.all([
    listPersons(view),
    labelsFor({ territories: view.territory }),
  ]);
  return { page, territories: labels.territories };
}

export default async function PeoplePage({ searchParams }: Props) {
  const view = parsePersonsView(await searchParams);
  let data;
  try {
    data = await load(view);
  } catch (error) {
    if (!(error instanceof CadreError && error.status === 403)) throw error;
    return (
      <>
        <Toolbar title="People" />
        <Notice>Reading persons needs data-viewer.</Notice>
      </>
    );
  }
  const { page, territories } = data;
  const go = (change: Partial<PersonsView>) =>
    personsHref({ ...view, ...change, offset: 0 });

  return (
    <>
      <Toolbar title="People" meta={formatNumber(page.total)} />
      <div className={styles.filters}>
        <div className={styles.search}>
          <ListSearch
            label="Search people"
            placeholder="Search names, aliases and record keys"
            path={PERSONS_PATH}
            q={view.q}
            params={{ status: view.status, territory: view.territory }}
          />
        </div>
        <div className={styles.chips}>
          {view.territory.map((id) => {
            const territory = territories.get(id);
            return (
              <FilterPill
                key={`territory-${id}`}
                name="Held office in"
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
      <div className={styles.list}>
        <Frame>
          <PersonsTable persons={page.results} />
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
