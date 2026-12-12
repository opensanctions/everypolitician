import { Table } from 'react-bootstrap';

import { formatStamp } from '@/lib/cadre/format';
import type { RecordRead } from '@/lib/cadre/types';
import styles from '@/styles/admin/RecordsTable.module.scss';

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
    <div className={styles.frame}>
      <Table size="sm" className={styles.table}>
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
              <td className={styles.mono}>{record.namespace}</td>
              <td className={styles.mono}>{record.key}</td>
              <td className={styles.stamp}>{formatStamp(record.created_at)}</td>
              <td className={styles.stamp}>{formatStamp(record.updated_at)}</td>
              <td className={styles.stamp}>
                {apiPath}/r/{record.namespace}/{record.key}
              </td>
            </tr>
          ))}
        </tbody>
      </Table>
    </div>
  );
}
