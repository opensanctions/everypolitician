import Code from '@/components/admin/Code';
import DataTable from '@/components/admin/DataTable';
import Id from '@/components/admin/Id';
import PartialDate from '@/components/admin/PartialDate';
import PositionLink from '@/components/admin/PositionLink';
import StatusText from '@/components/admin/StatusText';
import TerritoryLink from '@/components/admin/TerritoryLink';
import type {
  PositionDetail,
  TenureRead,
  TerritoryDetail,
} from '@/lib/cadre/types';
import styles from '@/styles/admin/TenuresTable.module.scss';

// Most sources give only the term an office-holder served in; its date stands in
// for the tenure's own, marked so a reader can tell the two apart.
function TenureDate({
  own,
  term,
  missing,
}: {
  own: string | null;
  term: string | null;
  missing?: string;
}) {
  if (own !== null || term === null) {
    return <PartialDate value={own} missing={missing} />;
  }
  return (
    <>
      <PartialDate value={term} />{' '}
      <span
        className={styles.term}
        title="The term's date: the tenure gives none of its own"
      >
        term
      </span>
    </>
  );
}

/**
 * List one page of a person's tenures: the position held, where, and when.
 *
 * Start and end fall back to the term's, marked as such. A current tenure's
 * missing end reads "open". A position cadre does not resolve
 * shows as the record the tenure names it by.
 */
export default function TenuresTable({
  tenures,
  positions,
  territories,
}: {
  tenures: TenureRead[];
  positions: Map<number, PositionDetail>;
  territories: Map<number, TerritoryDetail>;
}) {
  return (
    <DataTable>
      <thead>
        <tr>
          <th>Position</th>
          <th>Territory</th>
          <th>Start</th>
          <th>End</th>
          <th>Status</th>
        </tr>
      </thead>
      <tbody>
        {tenures.map((tenure) => {
          const position =
            tenure.position_id === null
              ? undefined
              : positions.get(tenure.position_id);
          const territory = position && territories.get(position.territory_id);
          return (
            <tr key={tenure.id}>
              <td>
                {position ? (
                  <PositionLink position={position} />
                ) : tenure.position_id !== null ? (
                  <Id id={tenure.position_id} />
                ) : (
                  <Code>
                    {tenure.position.namespace}/{tenure.position.key}
                  </Code>
                )}
              </td>
              <td>{territory && <TerritoryLink territory={territory} />}</td>
              <td>
                <TenureDate own={tenure.start_date} term={tenure.term_start} />
              </td>
              <td>
                <TenureDate
                  own={tenure.end_date}
                  term={tenure.term_end}
                  missing={tenure.status === 'current' ? 'open' : 'unknown'}
                />
              </td>
              <td>
                <StatusText status={tenure.status} />
              </td>
            </tr>
          );
        })}
      </tbody>
    </DataTable>
  );
}
