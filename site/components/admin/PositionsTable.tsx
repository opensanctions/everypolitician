import Link from 'next/link';
import { Table } from 'react-bootstrap';

import PositionTypeName from '@/components/admin/PositionTypeName';
import TerritoryName from '@/components/admin/TerritoryName';
import { formatStamp } from '@/lib/cadre/format';
import {
  POSITIONS_PATH,
  positionsHref,
  type PositionsView,
} from '@/lib/cadre/positions';
import type {
  BodyDetail,
  PositionRead,
  TerritoryDetail,
} from '@/lib/cadre/types';
import styles from '@/styles/admin/PositionsTable.module.scss';

/**
 * List one page of positions with their type, territory, body and status.
 *
 * A territory or body links to the list narrowed to it, keeping the view's other
 * filters, so a row is also a way into the filters.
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
    <Table size="sm" hover className={styles.table}>
      <thead>
        <tr>
          <th className={styles.label}>Position</th>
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
          return (
            <tr key={position.id}>
              <td>
                <Link
                  href={`${POSITIONS_PATH}${position.id}/`}
                  className={styles.name}
                >
                  {position.label}
                </Link>
              </td>
              <td>
                <PositionTypeName
                  code={position.position_type_code}
                  label={
                    position.position_type_code === null
                      ? undefined
                      : typeLabels.get(position.position_type_code)
                  }
                />
              </td>
              <td>
                {territory && (
                  <Link
                    href={positionsHref({
                      ...view,
                      territory: [territory.id],
                      offset: 0,
                    })}
                    className={styles.filter}
                  >
                    <TerritoryName territory={territory} />
                  </Link>
                )}
              </td>
              <td>
                {body && (
                  <Link
                    href={positionsHref({
                      ...view,
                      body: [body.id],
                      offset: 0,
                    })}
                    className={styles.filter}
                  >
                    {body.label}
                  </Link>
                )}
              </td>
              <td
                className={
                  position.status === 'active' ? styles.muted : undefined
                }
              >
                {position.status}
              </td>
              <td className={styles.stamp}>
                {formatStamp(position.changed_at)}
              </td>
            </tr>
          );
        })}
      </tbody>
    </Table>
  );
}
