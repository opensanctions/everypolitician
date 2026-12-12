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

/**
 * List one page of a person's tenures: the position held, where, and when.
 *
 * A current tenure's missing end reads "open". A position cadre does not resolve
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
                <PartialDate value={tenure.start_date} />
              </td>
              <td>
                <PartialDate
                  value={tenure.end_date}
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
