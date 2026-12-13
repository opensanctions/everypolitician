import AccountName from '@/components/admin/AccountName';
import Code from '@/components/admin/Code';
import DataTable from '@/components/admin/DataTable';
import EmptyState from '@/components/admin/EmptyState';
import FactRemove from '@/components/admin/FactRemove';
import Frame from '@/components/admin/Frame';
import Stamp from '@/components/admin/Stamp';
import type { FactResource } from '@/lib/cadre/facts';
import { formatHost } from '@/lib/cadre/format';
import type { FactRead, FactsRead } from '@/lib/cadre/types';
import styles from '@/styles/admin/FactsTable.module.scss';

/** Who edits a resource's facts, and which resource they are of. */
export type FactsEdit = {
  resource: FactResource;
  /** The signed-in account, whose own values are retired rather than deprecated. */
  me: number;
};

function FactRow({
  property,
  fact,
  first,
  author,
  edit,
}: {
  property: string;
  fact: FactRead;
  first: boolean;
  author: string | undefined;
  edit?: FactsEdit;
}) {
  const deprecated = fact.rank === 'deprecated';
  const sentAs =
    fact.original_value !== null && fact.original_value !== fact.value
      ? fact.original_value
      : null;
  return (
    <tr className={first ? styles.group : undefined}>
      <td className={styles.property}>{first && <Code>{property}</Code>}</td>
      <td className={deprecated ? styles.deprecated : undefined}>
        {fact.value}
        {sentAs && <div className={styles.sentAs}>sent as {sentAs}</div>}
      </td>
      <td>{fact.lang && <Code>{fact.lang}</Code>}</td>
      <td className={fact.rank === 'derived' ? styles.derived : undefined}>
        {fact.rank}
      </td>
      <td>
        {fact.source_url && (
          <a
            href={fact.source_url}
            target="_blank"
            rel="noopener noreferrer"
            title={fact.source_url}
          >
            <Code>{formatHost(fact.source_url)}</Code>
          </a>
        )}
      </td>
      <td title={`On the record ${fact.namespace}/${fact.key}`}>
        <AccountName id={fact.author} name={author} />
      </td>
      <td>
        <Stamp at={fact.updated_at} />
      </td>
      {edit && (
        <td>
          {fact.rank !== 'derived' && (
            <FactRemove
              resource={edit.resource}
              property={property}
              fact={fact}
              author={author}
              mine={fact.author === edit.me}
            />
          )}
        </td>
      )}
    </tr>
  );
}

/**
 * List a resource's facts, one row per value, grouped by property.
 *
 * Each row shows where the value came from and who wrote it: its rank, source and
 * author. A deprecated value, known to be false, is struck through; a derived one is
 * cadre's own, following from other data. With `edit`, each row but a derived one
 * can be retired or deprecated.
 */
export default function FactsTable({
  facts,
  authors,
  edit,
}: {
  facts: FactsRead;
  /** Account names by id, from `listAccountNames`. */
  authors: Record<number, string>;
  edit?: FactsEdit;
}) {
  const groups = Object.entries(facts).filter(([, values]) => values.length);
  if (groups.length === 0) return <EmptyState title="No facts." />;
  return (
    <Frame>
      <DataTable kind="log">
        <thead>
          <tr>
            <th>Property</th>
            <th>Value</th>
            <th>Lang</th>
            <th>Rank</th>
            <th>Source</th>
            <th>Author</th>
            <th>Updated</th>
            {edit && (
              <th>
                <span className="visually-hidden">Remove</span>
              </th>
            )}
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
                author={authors[fact.author]}
                edit={edit}
              />
            )),
          )}
        </tbody>
      </DataTable>
    </Frame>
  );
}
