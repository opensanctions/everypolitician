import Link from 'next/link';

import Code from '@/components/admin/Code';
import DataTable from '@/components/admin/DataTable';
import ExposureState, { ExposureMark } from '@/components/admin/ExposureState';
import Id from '@/components/admin/Id';
import PositionLink from '@/components/admin/PositionLink';
import { regimeHref } from '@/lib/admin/paths';
import type { PersonExposureRow } from '@/lib/cadre/exposure';
import { formatYears } from '@/lib/cadre/format';
import type { PositionDetail } from '@/lib/cadre/types';
import styles from '@/styles/admin/Exposure.module.scss';

function Position({
  id,
  positions,
}: {
  id: number;
  positions: Map<number, PositionDetail>;
}) {
  const position = positions.get(id);
  return position ? <PositionLink position={position} /> : <Id id={id} />;
}

/**
 * List what each regime says about a person, one row per position it covers.
 *
 * Rows come from `personExposureRows`. Each tenure's years open it through
 * `tenureHref`; phases that repeat the row above are greyed, so the rows that
 * differ stand out.
 */
export default function PersonExposureTable({
  rows,
  positions,
  tenureHref,
}: {
  rows: PersonExposureRow[];
  positions: Map<number, PositionDetail>;
  tenureHref: (id: number) => string;
}) {
  return (
    <DataTable kind="log">
      <thead>
        <tr>
          <th>Regime</th>
          <th>Position</th>
          <th>Tenures</th>
          <th>Now</th>
          <th>
            <ExposureMark state="exposed" />
            Exposed until
          </th>
          <th>
            <ExposureMark state="retained" />
            Retained until
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr
            key={`${row.regime}/${row.kind === 'held' ? row.position : 'lapsed'}`}
            className={row.first ? styles.group : undefined}
          >
            <td>
              {row.first && (
                <Link href={regimeHref(row.regime)}>
                  <Code>{row.regime}</Code>
                </Link>
              )}
            </td>
            {row.kind === 'held' ? (
              <>
                <td>
                  <Position id={row.position} positions={positions} />
                </td>
                <td>
                  <span className="d-inline-flex flex-wrap column-gap-2">
                    {row.tenures.map((t) => (
                      <Link key={t.id} href={tenureHref(t.id)}>
                        <Code>
                          {formatYears(
                            t.start_date ?? t.term_start,
                            t.ended_on,
                          )}
                        </Code>
                      </Link>
                    ))}
                  </span>
                </td>
                <td>
                  <ExposureState state={row.state} />
                </td>
                <td className={row.repeated ? 'text-body-tertiary' : undefined}>
                  {row.phases.exposed}
                </td>
                <td className={row.repeated ? 'text-body-tertiary' : undefined}>
                  {row.phases.retained}
                </td>
              </>
            ) : (
              <td colSpan={5} className="text-body-tertiary">
                Lapsed:{' '}
                {row.positions.map((id, i) => (
                  <span key={id}>
                    {i > 0 && '; '}
                    <Position id={id} positions={positions} />
                  </span>
                ))}
              </td>
            )}
          </tr>
        ))}
      </tbody>
    </DataTable>
  );
}
