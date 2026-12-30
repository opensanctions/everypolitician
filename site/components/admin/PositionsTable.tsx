import BodyLink from '@/components/admin/BodyLink';
import DataTable from '@/components/admin/DataTable';
import PositionLink from '@/components/admin/PositionLink';
import PositionTypeName from '@/components/admin/PositionTypeName';
import SortHeader, { type TableSorting } from '@/components/admin/SortHeader';
import Stamp from '@/components/admin/Stamp';
import StatusText from '@/components/admin/StatusText';
import TerritoryLink from '@/components/admin/TerritoryLink';
import type {
  BodyDetail,
  ListSort,
  PositionRead,
  TerritoryDetail,
} from '@/lib/cadre/types';

/** List one page of positions with their type, territory, body and status. */
export default function PositionsTable({
  positions,
  typeLabels,
  territories,
  bodies,
  sorting,
}: {
  positions: PositionRead[];
  typeLabels: Map<string, string>;
  territories: Map<number, TerritoryDetail>;
  bodies: Map<number, BodyDetail>;
  sorting?: TableSorting<ListSort>;
}) {
  return (
    <DataTable>
      <thead>
        <tr>
          <SortHeader column="label" sorting={sorting}>
            Position
          </SortHeader>
          <th>Type</th>
          <th>Territory</th>
          <th>Body</th>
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
                <PositionLink position={position} />
              </td>
              <td>
                <PositionTypeName
                  code={type}
                  label={type === null ? undefined : typeLabels.get(type)}
                />
              </td>
              <td>{territory && <TerritoryLink territory={territory} />}</td>
              <td>{body && <BodyLink body={body} />}</td>
              <td>
                <StatusText status={position.status} />
              </td>
              <td>
                <Stamp at={position.changed_at} />
              </td>
              <td>
                <Stamp at={position.created_at} />
              </td>
            </tr>
          );
        })}
      </tbody>
    </DataTable>
  );
}
