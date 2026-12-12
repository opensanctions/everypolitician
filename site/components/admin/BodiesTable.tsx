import { Table } from 'react-bootstrap';

import { formatStamp } from '@/lib/cadre/format';
import type { BodyDetail, BodyRead } from '@/lib/cadre/types';
import styles from '@/styles/admin/BodiesTable.module.scss';

/** List one page of bodies with their type, the body they are part of, and status. */
export default function BodiesTable({
  bodies,
  parents,
}: {
  bodies: BodyRead[];
  parents: Map<number, BodyDetail>;
}) {
  return (
    <Table hover className={styles.table}>
      <thead>
        <tr>
          <th className={styles.label}>Body</th>
          <th>Type</th>
          <th>Part of</th>
          <th>Status</th>
          <th>Changed</th>
        </tr>
      </thead>
      <tbody>
        {bodies.map((body) => (
          <tr key={body.id}>
            <td className={styles.name}>{body.label}</td>
            <td className={styles.mono}>{body.body_type_code}</td>
            <td className={styles.muted}>
              {body.parent_id === null
                ? ''
                : (parents.get(body.parent_id)?.label ?? `#${body.parent_id}`)}
            </td>
            <td className={body.status === 'active' ? styles.muted : undefined}>
              {body.status}
            </td>
            <td className={styles.stamp}>{formatStamp(body.changed_at)}</td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}
