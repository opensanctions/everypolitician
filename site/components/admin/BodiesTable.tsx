import BodyLink from '@/components/admin/BodyLink';
import BodyTypeName from '@/components/admin/BodyTypeName';
import DataTable from '@/components/admin/DataTable';
import Id from '@/components/admin/Id';
import Missing from '@/components/admin/Missing';
import Stamp from '@/components/admin/Stamp';
import StatusText from '@/components/admin/StatusText';
import TerritoryLink from '@/components/admin/TerritoryLink';
import type { BodyDetail, BodyRead, TerritoryDetail } from '@/lib/cadre/types';

/** List one page of bodies with their type, territory, the body they are part of, and status. */
export default function BodiesTable({
  bodies,
  typeLabels,
  territories,
  parents,
}: {
  bodies: BodyRead[];
  typeLabels: Map<string, string>;
  territories: Map<number, TerritoryDetail>;
  parents: Map<number, BodyDetail>;
}) {
  return (
    <DataTable>
      <thead>
        <tr>
          <th>Body</th>
          <th>Type</th>
          <th>Territory</th>
          <th>Part of</th>
          <th>Status</th>
          <th>Changed</th>
        </tr>
      </thead>
      <tbody>
        {bodies.map((body) => {
          const territory = territories.get(body.territory_id);
          const parent =
            body.parent_id === null ? undefined : parents.get(body.parent_id);
          const type = body.body_type_code;
          return (
            <tr key={body.id}>
              <td>
                <BodyLink body={body} />
              </td>
              <td>
                <BodyTypeName
                  code={type}
                  label={type === null ? undefined : typeLabels.get(type)}
                />
              </td>
              <td>{territory && <TerritoryLink territory={territory} />}</td>
              <td>
                {body.parent_id === null ? (
                  <Missing>top level</Missing>
                ) : parent ? (
                  <BodyLink body={parent} />
                ) : (
                  <Id id={body.parent_id} />
                )}
              </td>
              <td>
                <StatusText status={body.status} />
              </td>
              <td>
                <Stamp at={body.changed_at} />
              </td>
            </tr>
          );
        })}
      </tbody>
    </DataTable>
  );
}
