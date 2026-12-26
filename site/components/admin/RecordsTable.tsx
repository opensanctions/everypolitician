import Code from '@/components/admin/Code';
import DataTable from '@/components/admin/DataTable';
import Frame from '@/components/admin/Frame';
import Stamp from '@/components/admin/Stamp';
import type { RecordRead } from '@/lib/cadre/types';

/**
 * List the records of a resource: the keys jobs address it by.
 *
 * `apiPath` is the resource's collection in cadre's API, such as `/positions`, to
 * show the path a job writes each record to.
 */
export default function RecordsTable({
  records,
  apiPath,
}: {
  records: RecordRead[];
  apiPath: string;
}) {
  return (
    <Frame>
      <DataTable kind="log">
        <thead>
          <tr>
            <th>Namespace</th>
            <th>Key</th>
            <th>Created</th>
            <th>Last written</th>
            <th>API path</th>
          </tr>
        </thead>
        <tbody>
          {records.map((record) => (
            <tr key={`${record.namespace}/${record.key}`}>
              <td>
                <Code>{record.namespace}</Code>
              </td>
              <td>
                <Code>{record.key}</Code>
              </td>
              <td>
                <Stamp at={record.created_at} />
              </td>
              <td>
                <Stamp at={record.updated_at} />
              </td>
              <td>
                <Code>
                  {apiPath}/r/{record.namespace}/{record.key}
                </Code>
              </td>
            </tr>
          ))}
        </tbody>
      </DataTable>
    </Frame>
  );
}
