import Link from 'next/link';

import Code from '@/components/admin/Code';
import DataTable from '@/components/admin/DataTable';
import FilterLink from '@/components/admin/FilterLink';
import Id from '@/components/admin/Id';
import Missing from '@/components/admin/Missing';
import Num from '@/components/admin/Num';
import SortHeader, { type TableSorting } from '@/components/admin/SortHeader';
import Stamp from '@/components/admin/Stamp';
import StatusText from '@/components/admin/StatusText';
import TerritoryName from '@/components/admin/TerritoryName';
import { territoryHref } from '@/lib/admin/paths';
import type {
  ListSort,
  TerritoryDetail,
  TerritoryRead,
} from '@/lib/cadre/types';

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
  sorting,
}: {
  territories: TerritoryRead[];
  parents: Map<number, TerritoryDetail>;
  parentHref: (id: number) => string;
  sorting?: TableSorting<ListSort>;
}) {
  return (
    <DataTable>
      <thead>
        <tr>
          <SortHeader column="label" sorting={sorting}>
            Territory
          </SortHeader>
          <th>Level</th>
          <th>Parent</th>
          <th className="text-end">Population</th>
          <th>Status</th>
          <SortHeader column="changed" sorting={sorting}>
            Changed
          </SortHeader>
          <SortHeader column="created" sorting={sorting}>
            Created
          </SortHeader>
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
              <td className="text-end">
                <Num value={territory.population} />
              </td>
              <td>
                <StatusText status={territory.status} />
              </td>
              <td>
                <Stamp at={territory.changed_at} />
              </td>
              <td>
                <Stamp at={territory.created_at} />
              </td>
            </tr>
          );
        })}
      </tbody>
    </DataTable>
  );
}
