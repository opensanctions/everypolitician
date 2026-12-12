import Link from 'next/link';

import Code from '@/components/admin/Code';
import DataTable from '@/components/admin/DataTable';
import FilterLink from '@/components/admin/FilterLink';
import Id from '@/components/admin/Id';
import Missing from '@/components/admin/Missing';
import Num from '@/components/admin/Num';
import Stamp from '@/components/admin/Stamp';
import StatusText from '@/components/admin/StatusText';
import TerritoryName from '@/components/admin/TerritoryName';
import { territoryHref } from '@/lib/admin/paths';
import type { TerritoryDetail, TerritoryRead } from '@/lib/cadre/types';
import styles from '@/styles/admin/TerritoriesTable.module.scss';

/**
 * List one page of territories with their level, parent, population and status.
 *
 * A parent links to the list of its children, `parentHref`, so the rows are also a
 * way down and across the tree.
 */
export default function TerritoriesTable({
  territories,
  parents,
  parentHref,
}: {
  territories: TerritoryRead[];
  parents: Map<number, TerritoryDetail>;
  parentHref: (id: number) => string;
}) {
  return (
    <DataTable>
      <thead>
        <tr>
          <th>Territory</th>
          <th>Level</th>
          <th>Parent</th>
          <th className={styles.number}>Population</th>
          <th>Status</th>
          <th>Changed</th>
        </tr>
      </thead>
      <tbody>
        {territories.map((territory) => {
          const parent =
            territory.parent_id === null
              ? undefined
              : parents.get(territory.parent_id);
          return (
            <tr key={territory.id}>
              <td>
                <Link href={territoryHref(territory.id)}>
                  <TerritoryName territory={territory} />
                </Link>
              </td>
              <td>
                <Code>{territory.level}</Code>
              </td>
              <td>
                {territory.parent_id === null ? (
                  <Missing>top level</Missing>
                ) : (
                  <FilterLink href={parentHref(territory.parent_id)}>
                    {parent ? (
                      <TerritoryName territory={parent} />
                    ) : (
                      <Id id={territory.parent_id} />
                    )}
                  </FilterLink>
                )}
              </td>
              <td className={styles.number}>
                <Num value={territory.population} />
              </td>
              <td>
                <StatusText status={territory.status} />
              </td>
              <td>
                <Stamp at={territory.changed_at} />
              </td>
            </tr>
          );
        })}
      </tbody>
    </DataTable>
  );
}
