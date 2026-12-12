import { Metadata } from 'next';

import EmptyState from '@/components/admin/EmptyState';
import FilterMenu from '@/components/admin/FilterMenu';
import FilterPill from '@/components/admin/FilterPill';
import Frame from '@/components/admin/Frame';
import Id from '@/components/admin/Id';
import ListSearch from '@/components/admin/ListSearch';
import Notice from '@/components/admin/Notice';
import Pager from '@/components/admin/Pager';
import TerritoriesTable from '@/components/admin/TerritoriesTable';
import TerritoryName from '@/components/admin/TerritoryName';
import Toolbar from '@/components/admin/Toolbar';
import { PAGE_SIZE, type SearchValue } from '@/lib/admin/view';
import { TERRITORIES_PATH } from '@/lib/admin/paths';
import { CadreError } from '@/lib/cadre/errors';
import { labelsFor } from '@/lib/cadre/labels';
import { LEVELS, formatNumber } from '@/lib/cadre/format';
import {
  listTerritories,
  parseTerritoriesView,
  territoriesHref,
  type TerritoriesView,
} from '@/lib/cadre/territories';
import styles from '@/styles/admin/ListPage.module.scss';

export const metadata: Metadata = { title: 'Territories' };

type Props = { searchParams: Promise<Record<string, SearchValue>> };

async function load(view: TerritoriesView) {
  const page = await listTerritories(view);
  const labels = await labelsFor({
    territories: [...page.results.map((t) => t.parent_id), ...view.parent],
  });
  return { page, parents: labels.territories };
}

export default async function TerritoriesPage({ searchParams }: Props) {
  const view = parseTerritoriesView(await searchParams);
  let data;
  try {
    data = await load(view);
  } catch (error) {
    if (!(error instanceof CadreError && error.status === 403)) throw error;
    return (
      <>
        <Toolbar title="Territories" />
        <Notice>Reading territories needs data-viewer.</Notice>
      </>
    );
  }
  const { page, parents } = data;
  const go = (change: Partial<TerritoriesView>) =>
    territoriesHref({ ...view, ...change, offset: 0 });

  return (
    <>
      <Toolbar title="Territories" meta={formatNumber(page.total)} />
      <div className={styles.filters}>
        <div className={styles.search}>
          <ListSearch
            label="Search territories"
            placeholder="Search names, aliases, codes and record keys"
            path={TERRITORIES_PATH}
            q={view.q}
            params={{ level: view.level, parent: view.parent }}
          />
        </div>
        <div className={styles.chips}>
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
      <div className={styles.list}>
        <Frame>
          <TerritoriesTable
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
