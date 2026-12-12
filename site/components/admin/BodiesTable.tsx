import Code from '@/components/admin/Code';
import DataTable from '@/components/admin/DataTable';
import Id from '@/components/admin/Id';
import Missing from '@/components/admin/Missing';
import Stamp from '@/components/admin/Stamp';
import StatusText from '@/components/admin/StatusText';
import type { BodyDetail, BodyRead } from '@/lib/cadre/types';

/** List one page of bodies with their type, the body they are part of, and status. */
export default function BodiesTable({
  bodies,
  parents,
}: {
  bodies: BodyRead[];
  parents: Map<number, BodyDetail>;
}) {
  return (
    <DataTable>
      <thead>
        <tr>
          <th>Body</th>
          <th>Type</th>
          <th>Part of</th>
          <th>Status</th>
          <th>Changed</th>
        </tr>
      </thead>
      <tbody>
        {bodies.map((body) => (
          <tr key={body.id}>
            <td>{body.label}</td>
            <td>
              {body.body_type_code ? (
                <Code>{body.body_type_code}</Code>
              ) : (
                <Missing>none</Missing>
              )}
            </td>
            <td>
              {body.parent_id === null ? (
                <Missing>top level</Missing>
              ) : (
                (parents.get(body.parent_id)?.label ?? (
                  <Id id={body.parent_id} />
                ))
              )}
            </td>
            <td>
              <StatusText status={body.status} />
            </td>
            <td>
              <Stamp at={body.changed_at} />
            </td>
          </tr>
        ))}
      </tbody>
    </DataTable>
  );
}
