import Link from 'next/link';
import { PencilSquare } from 'react-bootstrap-icons';

import Code from '@/components/admin/Code';
import DataTable from '@/components/admin/DataTable';
import Hint from '@/components/admin/Hint';
import Id from '@/components/admin/Id';
import PartialDate from '@/components/admin/PartialDate';
import PersonLink from '@/components/admin/PersonLink';
import PositionLink from '@/components/admin/PositionLink';
import RecordRef from '@/components/admin/RecordRef';
import SortHeader, { type TableSorting } from '@/components/admin/SortHeader';
import StatusText from '@/components/admin/StatusText';
import TerritoryLink from '@/components/admin/TerritoryLink';
import type {
  PersonDetail,
  PositionDetail,
  TenureRead,
  TenureSort,
  TerritoryDetail,
} from '@/lib/cadre/types';

// A date the tenure does not give itself, with a marker saying where it came from.
function MarkedDate({
  value,
  marker,
  hint,
}: {
  value: string;
  marker: string;
  hint: string;
}) {
  return (
    <>
      <PartialDate value={value} />{' '}
      <Hint text={hint}>
        <span className="small text-body-secondary">{marker}</span>
      </Hint>
    </>
  );
}

// Most sources give only the term an office-holder served in; its date stands in
// for the tenure's own, marked so a reader can tell the two apart. Without either
// end, the day cadre counts the tenure over from stands in, marked as inferred.
function TenureDate({
  own,
  term,
  inferred = null,
  missing,
}: {
  own: string | null;
  term: string | null;
  inferred?: string | null;
  missing?: string;
}) {
  if (own !== null) return <PartialDate value={own} />;
  if (term !== null) {
    return (
      <MarkedDate
        value={term}
        marker="term"
        hint="The term's date: the tenure gives none of its own"
      />
    );
  }
  if (inferred !== null) {
    return (
      <MarkedDate
        value={inferred}
        marker="inferred"
        hint="Inferred by cadre from the body's terms, a declaration, the holder's death or a dissolution: the tenure gives no end of its own"
      />
    );
  }
  return <PartialDate value={null} missing={missing} />;
}

// One end of a tenure: its link when cadre resolves it and it was fetched, its id
// when only resolved, else the record the tenure names it by.
function End({
  link,
  resolved,
  record,
}: {
  link: React.ReactNode;
  resolved: number | null;
  record: TenureRead['person'];
}) {
  if (link) return link;
  if (resolved !== null) return <Id id={resolved} />;
  return <RecordRef record={record} />;
}

// The sources a tenure came from: the namespaces of its records, cadre's own aside.
function sources(tenure: TenureRead): string {
  const namespaces = new Set(tenure.records.map((r) => r.namespace));
  namespaces.delete('ep');
  return [...namespaces].join(', ');
}

/**
 * List one page of tenures: the other end of each, when, and where it came from.
 *
 * On a person, pass `positions` and `territories` to show what was held and where;
 * on a position, pass `persons` to show who held it. Start and end fall back to the
 * term's, marked as such; a missing end falls back to the day cadre counts the
 * tenure over from, marked as inferred, and else reads "open" when current. An end
 * cadre does not resolve shows as the record the tenure names it by. Each row links
 * to the tenure's dialog through `tenureHref`.
 */
export default function TenuresTable({
  tenures,
  tenureHref,
  sorting,
  ...ends
}: {
  tenures: TenureRead[];
  tenureHref: (id: number) => string;
  sorting?: TableSorting<TenureSort>;
} & (
  | {
      positions: Map<number, PositionDetail>;
      territories: Map<number, TerritoryDetail>;
    }
  | { persons: Map<number, PersonDetail> }
)) {
  const holders = 'persons' in ends ? ends.persons : null;
  return (
    <DataTable>
      <thead>
        <tr>
          {holders ? (
            <SortHeader column="person" sorting={sorting}>
              Person
            </SortHeader>
          ) : (
            <>
              <SortHeader column="position" sorting={sorting}>
                Position
              </SortHeader>
              <th>Territory</th>
            </>
          )}
          <SortHeader column="start" sorting={sorting}>
            Start
          </SortHeader>
          <SortHeader column="end" sorting={sorting}>
            End
          </SortHeader>
          <th>Status</th>
          <th>Sources</th>
          <th>
            <span className="visually-hidden">Open</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {tenures.map((tenure) => {
          const person =
            holders && tenure.person_id !== null
              ? holders.get(tenure.person_id)
              : undefined;
          const position =
            'positions' in ends && tenure.position_id !== null
              ? ends.positions.get(tenure.position_id)
              : undefined;
          const territory =
            'territories' in ends && position
              ? ends.territories.get(position.territory_id)
              : undefined;
          return (
            <tr key={tenure.id}>
              {holders ? (
                <td>
                  <End
                    link={person && <PersonLink person={person} />}
                    resolved={tenure.person_id}
                    record={tenure.person}
                  />
                  {person?.status === 'pending' && (
                    <span className="ms-2">
                      <StatusText status={person.status} />
                    </span>
                  )}
                </td>
              ) : (
                <>
                  <td>
                    <End
                      link={position && <PositionLink position={position} />}
                      resolved={tenure.position_id}
                      record={tenure.position}
                    />
                  </td>
                  <td>
                    {territory && <TerritoryLink territory={territory} />}
                  </td>
                </>
              )}
              <td>
                <TenureDate own={tenure.start_date} term={tenure.term_start} />
              </td>
              <td>
                <TenureDate
                  own={tenure.end_date}
                  term={tenure.term_end}
                  inferred={tenure.ended_on}
                  missing={tenure.status === 'current' ? 'open' : 'unknown'}
                />
              </td>
              <td>
                <StatusText status={tenure.status} />
              </td>
              <td>
                <Code>{sources(tenure)}</Code>
              </td>
              <td>
                <Hint text="Open tenure">
                  <Link
                    href={tenureHref(tenure.id)}
                    className="link-secondary"
                    aria-label={`Open tenure ${tenure.id}`}
                  >
                    <PencilSquare aria-hidden="true" />
                  </Link>
                </Hint>
              </td>
            </tr>
          );
        })}
      </tbody>
    </DataTable>
  );
}
