import AccountName from '@/components/admin/AccountName';
import Code from '@/components/admin/Code';
import DataTable from '@/components/admin/DataTable';
import EmptyState from '@/components/admin/EmptyState';
import ExternalLink from '@/components/admin/ExternalLink';
import FactRemove from '@/components/admin/FactRemove';
import FactValue from '@/components/admin/FactValue';
import Frame from '@/components/admin/Frame';
import Hint from '@/components/admin/Hint';
import RecordRef from '@/components/admin/RecordRef';
import Stamp from '@/components/admin/Stamp';
import type { FactResource, FactValues } from '@/lib/cadre/facts';
import { formatHost, formatRecord } from '@/lib/cadre/format';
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
  values,
  edit,
}: {
  property: string;
  fact: FactRead;
  first: boolean;
  author: string | undefined;
  values: FactValues;
  edit?: FactsEdit;
}) {
  const deprecated = fact.rank === 'deprecated';
  const verbatim =
    fact.original_value !== null && fact.original_value !== fact.value
      ? fact.original_value
      : null;
  const propertyLabel = values.labels[property];
  const langLabel = fact.lang ? values.languages[fact.lang] : undefined;
  return (
    <tr className={first ? styles.group : undefined}>
      <td className="text-body-secondary">
        {first && <Code title={propertyLabel}>{property}</Code>}
      </td>
      <td
        className={
          deprecated
            ? 'text-decoration-line-through text-body-secondary'
            : undefined
        }
      >
        <FactValue
          value={fact.value}
          type={values.types[property]}
          territories={values.territories}
        />
        {verbatim && (
          <div className="small text-body-secondary">
            {fact.rank === 'derived' ? 'derived from' : 'verbatim'}: {verbatim}
          </div>
        )}
      </td>
      <td>{fact.lang && <Code title={langLabel}>{fact.lang}</Code>}</td>
      <td
        className={fact.rank === 'derived' ? 'text-body-secondary' : undefined}
      >
        {fact.rank}
      </td>
      <td>
        {fact.source_url && (
          <ExternalLink href={fact.source_url}>
            <Code>{formatHost(fact.source_url)}</Code>
          </ExternalLink>
        )}
      </td>
      <td>
        <div className={`text-truncate ${styles.record}`}>
          <Hint text={formatRecord(fact)}>
            <RecordRef record={fact} />
          </Hint>
        </div>
      </td>
      <td>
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
              propertyLabel={propertyLabel}
              langLabel={langLabel}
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
 * Each row shows where the value came from and who wrote it: its rank, source, record
 * and author. A deprecated value, known to be false, is struck through; a derived one is
 * cadre's own, following from other data. With `edit`, each row but a derived one
 * can be retired or deprecated. Values show by their property's type, from
 * `loadFactValues`.
 */
export default function FactsTable({
  facts,
  authors,
  values,
  edit,
}: {
  facts: FactsRead;
  /** Account names by id, from `listAccountNames`. */
  authors: Record<number, string>;
  values: FactValues;
  edit?: FactsEdit;
}) {
  const groups = Object.entries(facts).filter(([, group]) => group.length);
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
            <th>Record</th>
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
          {groups.flatMap(([property, group]) =>
            group.map((fact, i) => (
              <FactRow
                key={fact.id}
                property={property}
                fact={fact}
                first={i === 0}
                author={authors[fact.author]}
                values={values}
                edit={edit}
              />
            )),
          )}
        </tbody>
      </DataTable>
    </Frame>
  );
}
