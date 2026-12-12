import Link from 'next/link';

import DataTable from '@/components/admin/DataTable';
import FilterLink from '@/components/admin/FilterLink';
import PositionTypeName from '@/components/admin/PositionTypeName';
import Stamp from '@/components/admin/Stamp';
import StatusText from '@/components/admin/StatusText';
import TerritoryLink from '@/components/admin/TerritoryLink';
import { positionHref } from '@/lib/admin/paths';
import { positionsHref, type PositionsView } from '@/lib/cadre/positions';
import type {
  BodyDetail,
  PositionRead,
  TerritoryDetail,
} from '@/lib/cadre/types';

/**
 * List one page of positions with their type, territory, body and status.
 *
 * A territory links to its page. A body links to the list narrowed to it, keeping
 * the view's other filters, so a row is also a way into the filters.
 */
export default function PositionsTable({
  positions,
  view,
  typeLabels,
  territories,
  bodies,
}: {
  positions: PositionRead[];
  view: PositionsView;
  typeLabels: Map<string, string>;
  territories: Map<number, TerritoryDetail>;
  bodies: Map<number, BodyDetail>;
}) {
  return (
    <DataTable>
      <thead>
        <tr>
          <th>Position</th>
          <th>Type</th>
          <th>Territory</th>
          <th>Body</th>
          <th>Status</th>
          <th>Changed</th>
        </tr>
      </thead>
      <tbody>
        {positions.map((position) => {
          const territory = territories.get(position.territory_id);
          const body =
            position.body_id === null
              ? undefined
              : bodies.get(position.body_id);
          const type = position.position_type_code;
          return (
            <tr key={position.id}>
              <td>
                <Link href={positionHref(position.id)}>{position.label}</Link>
              </td>
              <td>
                <PositionTypeName
                  code={type}
                  label={type === null ? undefined : typeLabels.get(type)}
                />
              </td>
              <td>{territory && <TerritoryLink territory={territory} />}</td>
              <td>
                {body && (
                  <FilterLink
                    href={positionsHref({
                      ...view,
                      body: [body.id],
                      offset: 0,
                    })}
                  >
                    {body.label}
                  </FilterLink>
                )}
              </td>
              <td>
                <StatusText status={position.status} />
              </td>
              <td>
                <Stamp at={position.changed_at} />
              </td>
            </tr>
          );
        })}
      </tbody>
    </DataTable>
  );
}
