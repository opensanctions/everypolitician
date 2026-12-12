import { Metadata } from 'next';

import EmptyState from '@/components/admin/EmptyState';
import Frame from '@/components/admin/Frame';
import ListSearch from '@/components/admin/ListSearch';
import Notice from '@/components/admin/Notice';
import Pager from '@/components/admin/Pager';
import PersonsTable from '@/components/admin/PersonsTable';
import Toolbar from '@/components/admin/Toolbar';
import { PERSONS_PATH } from '@/lib/admin/paths';
import { PAGE_SIZE, type SearchValue } from '@/lib/admin/view';
import { CadreError } from '@/lib/cadre/errors';
import { formatNumber } from '@/lib/cadre/format';
import {
  listPersons,
  parsePersonsView,
  personsHref,
} from '@/lib/cadre/persons';
import styles from '@/styles/admin/ListPage.module.scss';

export const metadata: Metadata = { title: 'People' };

type Props = { searchParams: Promise<Record<string, SearchValue>> };

export default async function PeoplePage({ searchParams }: Props) {
  const view = parsePersonsView(await searchParams);
  let page;
  try {
    page = await listPersons(view);
  } catch (error) {
    if (!(error instanceof CadreError && error.status === 403)) throw error;
    return (
      <>
        <Toolbar title="People" />
        <Notice>Reading persons needs data-viewer.</Notice>
      </>
    );
  }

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
            params={{}}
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
