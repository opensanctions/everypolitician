import { Table } from 'react-bootstrap';

import { formatStamp, sourceHost } from '@/lib/cadre/format';
import type { FactRead, FactsRead } from '@/lib/cadre/types';
import styles from '@/styles/admin/FactsTable.module.scss';

function FactRow({
  property,
  fact,
  first,
}: {
  property: string;
  fact: FactRead;
  first: boolean;
}) {
  const deprecated = fact.rank === 'deprecated';
  const sentAs =
    fact.original_value !== null && fact.original_value !== fact.value
      ? fact.original_value
      : null;
  return (
    <tr className={first ? styles.group : undefined}>
      <td className={styles.property}>{first ? property : ''}</td>
      <td className={deprecated ? styles.deprecated : undefined}>
        {fact.value}
        {sentAs && <div className={styles.sentAs}>sent as {sentAs}</div>}
      </td>
      <td className={styles.mono}>{fact.lang}</td>
      <td className={fact.rank === 'derived' ? styles.muted : undefined}>
        {fact.rank}
      </td>
      <td className={styles.mono}>
        {fact.source_url && (
          <a
            href={fact.source_url}
            target="_blank"
            rel="noopener noreferrer"
            title={fact.source_url}
          >
            {sourceHost(fact.source_url)}
          </a>
        )}
      </td>
      <td
        className={styles.mono}
        title={`On the record ${fact.namespace}/${fact.key}`}
      >
        #{fact.author}
      </td>
      <td className={styles.stamp}>{formatStamp(fact.updated_at)}</td>
    </tr>
  );
}

/**
 * List a resource's facts, one row per value, grouped by property.
 *
 * Each row shows where the value came from and who wrote it: its rank, source and
 * author. A deprecated value, known to be false, is struck through; a derived one is
 * cadre's own, following from other data.
 */
export default function FactsTable({ facts }: { facts: FactsRead }) {
  const groups = Object.entries(facts).filter(([, values]) => values.length);
  if (groups.length === 0) {
    return <p className={styles.empty}>No facts.</p>;
  }
  return (
    <div className={styles.frame}>
      <Table size="sm" className={styles.table}>
        <thead>
          <tr>
            <th>Property</th>
            <th>Value</th>
            <th>Lang</th>
            <th>Rank</th>
            <th>Source</th>
            <th>Author</th>
            <th>Updated</th>
          </tr>
        </thead>
        <tbody>
          {groups.flatMap(([property, values]) =>
            values.map((fact, i) => (
              <FactRow
                key={fact.id}
                property={property}
                fact={fact}
                first={i === 0}
              />
            )),
          )}
        </tbody>
      </Table>
    </div>
  );
}
