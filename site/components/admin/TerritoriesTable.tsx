import Link from 'next/link';
import { Table } from 'react-bootstrap';

import TerritoryName from '@/components/admin/TerritoryName';
import { formatStamp } from '@/lib/cadre/format';
import { TERRITORIES_PATH } from '@/lib/cadre/territories';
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
    <Table hover className={styles.table}>
      <thead>
        <tr>
          <th className={styles.label}>Territory</th>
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
                <Link
                  href={`${TERRITORIES_PATH}${territory.id}/`}
                  className={styles.name}
                >
                  <TerritoryName territory={territory} />
                </Link>
              </td>
              <td className={styles.mono}>{territory.level}</td>
              <td>
                {parent ? (
                  <Link href={parentHref(parent.id)} className={styles.filter}>
                    <TerritoryName territory={parent} />
                  </Link>
                ) : (
                  <span className={styles.none}>top level</span>
                )}
              </td>
              <td className={styles.number}>
                {territory.population === null ? (
                  <span
                    className={styles.unknown}
                    title="Rules with a minimum population skip a territory whose population is unknown"
                  >
                    unknown
                  </span>
                ) : (
                  territory.population.toLocaleString('en')
                )}
              </td>
              <td
                className={
                  territory.status === 'active' ? styles.muted : undefined
                }
              >
                {territory.status}
              </td>
              <td className={styles.stamp}>
                {formatStamp(territory.changed_at)}
              </td>
            </tr>
          );
        })}
      </tbody>
    </Table>
  );
}
